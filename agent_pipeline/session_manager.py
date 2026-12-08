# class SupportSession:

#     def __init__(self):
#         self.reported_issue = ""
#         self.guidance = []
#         self.actions = []
#         self.unanswered_questions = []

#     def add_guidance(self, text, source):
#         self.guidance.append({
#             "text": text,
#             "source": source
#         })

#     def add_action(self, action, source=""):

#         for index, item in enumerate(self.actions, start=1):
#             if item["action"].lower() == action.lower():
#                 return index

#         self.actions.append({
#             "action": action,
#             "source": source,
#             "attempted": False,
#             "outcome": None
#         })

#         return len(self.actions)

#     def record_outcome(self, action_number, outcome):
#         if outcome not in ("SUCCESS", "FAILURE", "SKIPPED"):
#             raise ValueError("Invalid outcome")

#         action = self.actions[action_number - 1]
#         action["attempted"] = outcome != "SKIPPED"
#         action["outcome"] = outcome

#     def add_question(self, question):
#         if question not in self.unanswered_questions:
#             self.unanswered_questions.append(question)


from uuid import uuid4
from datetime import datetime, timezone
import re

class HelpdeskSession:

    def __init__(self):
        self.reset()

    def reset(self):
        self.employee_messages = []
        self.steps = {}
        self.guidance = []
        self.outcomes = []
        self.summaries = []

    def add_employee_message(self, text):
        if text.strip():
            self.employee_messages.append(text.strip())

    def add_guidance(self, answer, track_as_step=False):
        step_id = None

        if track_as_step:
            step_id = "step-" + uuid4().hex[:8]

            self.steps[step_id] = {
                "step_id": step_id,
                "instruction": answer,
                "status": "SUGGESTED"
            }

        self.guidance.append({
            "step_id": step_id,
            "text": answer
        })

        return step_id

    def record(self, step_id, result, notes=""):
        result = result.upper()

        if step_id not in self.steps:
            return {
                "status": "REJECTED",
                "confirmation": "Unknown step ID."
            }

        if result not in {"SUCCESS", "FAILURE", "SKIPPED"}:
            return {
                "status": "REJECTED",
                "confirmation": "Invalid outcome."
            }

        previous = next(
            (item for item in reversed(self.outcomes)
             if item["step_id"] == step_id),
            None
        )

        if previous and previous["result"] == result and previous["notes"] == notes:
            return {
                "status": "ALREADY_RECORDED",
                "confirmation": f"{step_id}: {result} already recorded."
            }

        outcome = {
            "step_id": step_id,
            "result": result,
            "notes": notes,
            "reported_at": datetime.now(timezone.utc).isoformat(),
            "basis": "EMPLOYEE_REPORTED"
        }

        self.outcomes.append(outcome)
        self.steps[step_id]["status"] = result

        return {
            "status": "RECORDED",
            "outcome": outcome,
            "confirmation": f"{step_id}: {result} recorded (employee-reported)."
        }

    def prepare_summary(self):
        if not self.employee_messages:
            return {
                "status": "REJECTED",
                "confirmation": "No employee issue recorded."
            }

        latest = {
            item["step_id"]: item
            for item in self.outcomes
        }

        draft = {
            "summary_id": "summary-" + uuid4().hex[:8],
            "status": "DRAFT",
            "issue_employee_reported": self.employee_messages[0],
            "details_employee_reported": self.employee_messages[1:],
            "guidance_shared": list(self.guidance),
            "reported_outcomes": list(self.outcomes),
            "steps_without_reported_outcome": [
                step_id for step_id in self.steps
                if step_id not in latest
            ],
            "unresolved_questions": [],
            "root_cause": "Not established",
            "ticket_created": False
        }

        self.summaries.append(draft)

        return {
            "status": "DRAFT_PREPARED",
            "summary_id": draft["summary_id"],
            "guidance_items": len(self.guidance),
            "reported_outcomes": len(self.outcomes),
            "ticket_created": False,
            "confirmation": "Escalation draft prepared. No ticket submitted."
        }


def format_summary(draft):
    lines = [
        "=== IT SUPPORT ESCALATION DRAFT ===",
        "",
        "Reported Issue:",
        draft["issue_employee_reported"]
    ]

    # Additional employee details
    details = draft["details_employee_reported"]

    if details:
        lines.extend(["", "Additional Employee Details:"])
        lines.extend(f"- {text}" for text in details)

    # Troubleshooting guidance
    lines.extend(["", "Troubleshooting Guidance Shared:"])

    if draft["guidance_shared"]:
        for item in draft["guidance_shared"]:
            lines.append(
                f"\n{item['step_id'] or 'General guidance'}:\n"
                f"{item['text']}"
            )
    else:
        lines.append("- None")

    # Employee-reported outcomes
    lines.extend(["", "Troubleshooting Outcomes:"])

    if not draft["reported_outcomes"]:
        lines.append("- No outcomes reported")

    for item in draft["reported_outcomes"]:
        lines.append(
            f"- {item['step_id']}: {item['result']} "
            "(employee-reported)"
        )

        if item["notes"]:
            lines.append(f"  Notes: {item['notes']}")

        if item["result"] == "SKIPPED":
            lines.append("  Not attempted")

    # Suggested procedures without reported outcomes
    lines.extend([
        "",
        "Suggested Procedures Without Reported Outcomes:"
    ])

    pending = draft["steps_without_reported_outcome"]

    if pending:
        lines.extend(f"- {step_id}" for step_id in pending)
    else:
        lines.append("- None")

    # Escalation status
    lines.extend([
        "",
        "Root Cause: Not established",
        "Status: DRAFT ONLY",
        "No support ticket has been created or submitted.",
        "",
    ])

    return "\n".join(lines)