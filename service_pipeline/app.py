import asyncio
from dataclasses import dataclass, field
from uuid import uuid4
from typing import Literal

from fastapi import HTTPException
from pydantic import ConfigDict, Field
from pathlib import Path
from fastapi.responses import FileResponse
from iat_service.iat_app import IATApp
from iat_service.router import IATRouter
from iat_service.models import (
    IATRequest,
    IATResponse,
    IATServiceConfig,
    IATAppRouters,
    IATRouterArgs,
)

from agent_pipeline.session_manager import HelpdeskSession
from agent_pipeline.support_agent import build_agent, run_turn


class ChatRequest(IATRequest):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=None,
    )

    message: str = Field(min_length=1)
    conversation_id: str | None = None


class ChatResponse(IATResponse):
    model_config = ConfigDict(
        populate_by_name=True,
        alias_generator=None,
    )

    status: Literal["COMPLETE", "INCOMPLETE", "ERROR"]
    conversation_id: str
    answer: str
    step_ids: list[str]
    recorded_outcomes: list[dict]
    escalation_summary: dict | None


@dataclass
class Conversation:
    session: HelpdeskSession
    agent: object
    history: list = field(default_factory=list)


class HelpdeskService:

    def __init__(self):
        self.conversations = {}
        self.lock = asyncio.Lock()

    async def chat(self, request: ChatRequest):

        # Serialize local Ollama requests
        async with self.lock:

            conversation_id = request.conversation_id

            if conversation_id is None:

                session = HelpdeskSession()
                agent = await build_agent(session)

                conversation_id = "conv-" + uuid4().hex

                conversation = Conversation(
                    session=session,
                    agent=agent,
                )

                self.conversations[conversation_id] = conversation

            else:

                conversation = self.conversations.get(
                    conversation_id
                )

                if conversation is None:
                    raise HTTPException(
                        status_code=404,
                        detail="Unknown conversation ID."
                    )

            result = await run_turn(
                agent=conversation.agent,
                session=conversation.session,
                history=conversation.history,
                employee_input=request.message,
            )

            conversation.history = result["history"]

            session = conversation.session

            return ChatResponse(
                status=result["status"],
                conversation_id=conversation_id,
                answer=result["response"],
                step_ids=list(session.steps.keys()),
                recorded_outcomes=list(session.outcomes),
                escalation_summary=(
                    session.summaries[-1]
                    if session.summaries
                    else None
                ),
            )


class ChatRouter(IATRouter):

    async def __call__(
        self,
        request: ChatRequest,
    ) -> ChatResponse:

        service = self.additional_kwargs["helpdesk_service"]
        return await service.chat(request)


service = HelpdeskService()

config = IATServiceConfig(
    routers={
        "chat": IATAppRouters(
            label="chat",
            router_class=ChatRouter,
            router_args=IATRouterArgs(
                path="/chat",
                methods=["POST"],
                response_model=ChatResponse,
            ),
            additional_kwargs={
                "helpdesk_service": service,
            },
        )
    }
)

iat_application = IATApp(
    config=config,
    router_args=list(config.routers.values()),
    middlewares=[],
    shutdown_hooks={},
    health_checks_calls={},
)

app = iat_application.app

FRONTEND_PATH = (
    Path(__file__).resolve().parent.parent
    / "frontend"
    / "index.html"
)

@app.get("/", include_in_schema=False)
async def frontend():
    return FileResponse(FRONTEND_PATH)