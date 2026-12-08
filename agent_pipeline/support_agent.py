import asyncio
import logging
import re
import time
import yaml

from pathlib import Path

from langchain_core.messages import HumanMessage, AIMessage
from iat_agent.interfaces.interfaces import ConfigCrate, InputCrate
from iat_agent.pipelines.pipeline import IATAgentPipeline

from agent_pipeline.agent_tools import (
    SearchKnowledgeInput,
    DocumentSectionInput,
    RecordOutcomeInput,
    EscalationSummaryInput,
)

from agent_pipeline.session_manager import (
    HelpdeskSession,
    format_summary,
)


logging.disable(logging.DEBUG)

CONFIG_PATH = Path(__file__).parent / "agent_config.yaml"

HISTORY_EXCHANGES = 2


def clean_response(text):
    """Remove reasoning and basic Markdown formatting."""

    if not isinstance(text, str):
        return ""

    if "</think>" in text:
        text = text.rsplit("</think>", 1)[-1]

    # Reject unfinished reasoning
    if "<think>" in text:
        return ""

    # Remove Markdown bold and italic markers
    text = text.replace("**", "")
    text = re.sub(r"(?<!\w)\*(?!\s)|(?<!\s)\*(?!\w)", "", text)

    return text.strip()


def get_final_response(messages):
    """Extract a completed final AI response."""

    final_message = next(
        (
            message
            for message in reversed(messages)
            if isinstance(message, AIMessage)
            and not message.tool_calls
        ),
        None
    )

    if final_message is None:
        return None

    finish_reason = final_message.response_metadata.get(
        "finish_reason"
    )

    if finish_reason == "length":
        return None

    return clean_response(final_message.content)


def build_session_context(session, employee_input):
    """Provide previous troubleshooting outcomes to the agent."""

    issue = (
        session.employee_messages[0]
        if session.employee_messages
        else employee_input
    )

    lines = [
        f"Original reported issue: {issue}",
        "",
        "Previous troubleshooting procedures:"
    ]

    if not session.steps:
        lines.append("None")
    else:
        for step_id, step in session.steps.items():

            lines.append(
                f"\n{step_id}:\n"
                f"{step['instruction']}\n"
                f"Employee-reported status: {step['status']}"
            )

    lines.extend([
        "",
        f"Current employee question: {employee_input}",
        "",
        "Use retrieved documentation for troubleshooting.",
        "Do not assume suggested procedures were attempted.",
        "Do not repeat previously unsuccessful procedures.",
        "If no additional verified guidance exists, say so."
    ])

    return "\n".join(lines)

async def build_agent(session):
    """Initialize the IAT agent with a shared helpdesk session."""

    with open(CONFIG_PATH, encoding="utf-8") as file:
        config = ConfigCrate(**yaml.safe_load(file))

    # Register tool input schemas
    config.lambdas["search_knowledge"].lambda_schema = SearchKnowledgeInput
    config.lambdas["get_document_section"].lambda_schema = DocumentSectionInput
    config.lambdas["record_troubleshooting_outcome"].lambda_schema = RecordOutcomeInput
    config.lambdas["prepare_escalation_summary"].lambda_schema = EscalationSummaryInput

    # Connect session-dependent tools
    config.lambdas["record_troubleshooting_outcome"].config = session
    config.lambdas["prepare_escalation_summary"].config = session

    # Initialize the IAT Agent SDK
    agent = await IATAgentPipeline.instantiate(config)

    return agent

async def run_turn(agent, session, history, employee_input):
    """
    Process one employee message.

    Returns:
        response: Assistant response
        history: Updated conversation history
        status: COMPLETE, INCOMPLETE, or ERROR
    """

    employee_input = employee_input.strip()

    if not employee_input:
        return {
            "response": "Please enter a message.",
            "history": history,
            "status": "ERROR"
        }

    outcome_match = re.fullmatch(
        r"(step-[a-fA-F0-9]{8})\s*:\s*(SUCCESS|FAILURE|SKIPPED)",
        employee_input,
        re.IGNORECASE
    )

    if outcome_match:
        step_id = outcome_match.group(1).lower()
        outcome = outcome_match.group(2).upper()

        receipt = session.record(step_id, outcome)

        response = receipt["confirmation"]

        if receipt["status"] == "RECORDED":
            response += (
                "\nYou can continue troubleshooting "
                "or request an escalation summary."
            )

        return {
            "response": response,
            "history": history,
            "status": "COMPLETE"
        }

    escalation_request = re.search(
        r"\b(escalat(?:e|ion)|escalation summary|support ticket|handoff)\b",
        employee_input,
        re.IGNORECASE
    )

    if escalation_request:
        receipt = session.prepare_summary()

        if receipt["status"] == "DRAFT_PREPARED":
            response = format_summary(session.summaries[-1])
        else:
            response = receipt["confirmation"]

        return {
            "response": response,
            "history": history,
            "status": "COMPLETE"
        }

    context_message = build_session_context(
        session,
        employee_input
    )

    current_history = history + [
        HumanMessage(content=context_message)
    ]

    try:
        result = await agent.lowcode_pipeline_async(
            pipeline_input=InputCrate(
                pipeline_placeholders={
                    "messages": current_history
                }
            ),
            predefined_runtime_graph_label="support_graph",
            framework_config={
                "recursion_limit": 12
            }
        )

        messages = result.output["messages"]

        assistant_response = get_final_response(messages)

        if not assistant_response:
            return {
                "response": "Response incomplete. Please retry.",
                "history": history,
                "status": "INCOMPLETE"
            }

        session.add_employee_message(employee_input)

        has_procedure = bool(
            re.search(
                r"(?m)^\s*1[.)]\s+",
                assistant_response
            )
        )

        if has_procedure:
            step_id = session.add_guidance(
                assistant_response,
                track_as_step=True
            )

            display_response = (
                f"{assistant_response}\n\n"
                f"Procedure ID: {step_id}\n"
                "Report the outcome using:\n"
                f"{step_id}: SUCCESS / FAILURE / SKIPPED"
            )

        else:
            session.add_guidance(
                assistant_response,
                track_as_step=False
            )

            display_response = assistant_response

        # 8. Update conversation history
        updated_history = history + [
            HumanMessage(content=employee_input),
            AIMessage(content=assistant_response)
        ]

        updated_history = updated_history[-4:]

        return {
            "response": display_response,
            "history": updated_history,
            "status": "COMPLETE"
        }

    except Exception as error:
        return {
            "response": f"Agent error: {error}",
            "history": history,
            "status": "ERROR"
        }

async def main():

    # Initialize session and agent
    session = HelpdeskSession()
    agent = await build_agent(session)

    history = []

    print("IT Escalation Assistant Ready!")
    print("Type 'exit' to stop.\n")

    while True:

        employee_input = input("Employee: ").strip()

        if employee_input.lower() == "exit":
            break

        if not employee_input:
            continue

        start_time = time.perf_counter()

        print("Agent processing...")

        result = await run_turn(
            agent=agent,
            session=session,
            history=history,
            employee_input=employee_input
        )
        print("\nAssistant:", result["response"], "\n")
        history = result["history"]
        elapsed_time = time.perf_counter() - start_time
        print(f"Response time: {elapsed_time:.2f} seconds\n")

if __name__ == "__main__":
    asyncio.run(main())