import os
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from assistant import create_gemini_client
from main import AssistantSession
from providers.api_provider import TaskManager, TaskManagerError


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=4000)
    session_id: UUID | None = None
    revision: int = Field(default=0, ge=0)


@dataclass
class Conversation:
    owner: tuple[str, str]
    session: AssistantSession = field(default_factory=AssistantSession)
    last_used: float = field(default_factory=monotonic)
    lock: Lock = field(default_factory=Lock)
    revision: int = 0
    last_reply: str = ""


def fail(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


def create_app(
    shared_api_url: str | None = None, allowed_origins: list[str] | None = None,
) -> FastAPI:
    api_url = (os.getenv("ASSISTANT_SHARED_API_URL", "") if shared_api_url is None else shared_api_url).strip()
    if api_url:
        url = urlsplit(api_url)
        if url.scheme != "https" and url.hostname not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("Set ASSISTANT_SHARED_API_URL to an HTTPS API base URL.")
        TaskManager(api_url)
    if allowed_origins is None:
        allowed_origins = [
            origin.strip().rstrip("/")
            for origin in os.getenv("ASSISTANT_CORS_ORIGINS", "").split(",") if origin.strip()
        ]
    for origin in allowed_origins:
        url = urlsplit(origin)
        if url.scheme not in ("http", "https") or not url.hostname or url.path or url.query or url.fragment or url.username:
            raise ValueError("ASSISTANT_CORS_ORIGINS must contain exact dashboard origins.")

    app = FastAPI(title="AI Executive Assistant")
    app.add_middleware(
        CORSMiddleware, allow_origins=allowed_origins, allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )
    conversations: dict[UUID, Conversation] = {}
    conversations_lock = Lock()

    @app.middleware("http")
    async def prevent_caching(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(HTTPException)
    async def http_error(_, error: HTTPException):
        detail = error.detail if isinstance(error.detail, dict) else {
            "code": "HTTP_ERROR", "message": str(error.detail),
        }
        return JSONResponse(status_code=error.status_code, content={"success": False, **detail})

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_, __):
        return JSONResponse(status_code=422, content={
            "success": False, "code": "VALIDATION_ERROR", "message": "Check the assistant request fields.",
        })

    def authenticate(authorization: str | None) -> tuple[TaskManager, tuple[str, str]]:
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise fail(401, "AUTH_REQUIRED", "Sign in to your workspace.")
        if not api_url:
            raise fail(503, "ASSISTANT_UNAVAILABLE", "The assistant has no shared backend configured.")
        manager = TaskManager(api_url, token.strip())
        try:
            return manager, manager.signed_in_identity()
        except TaskManagerError as error:
            raise fail(error.status, error.code or "SHARED_BACKEND_ERROR", str(error)) from error

    def get_conversation(session_id: UUID | None, owner: tuple[str, str]) -> tuple[UUID, Conversation]:
        current = monotonic()
        with conversations_lock:
            expired = [
                key for key, value in conversations.items()
                if current - value.last_used >= 3600 and not value.lock.locked()
            ]
            for key in expired:
                del conversations[key]
            if session_id is None:
                if len(conversations) >= 256:
                    raise fail(503, "ASSISTANT_BUSY", "The assistant is busy. Try again later.")
                session_id = uuid4()
                conversations[session_id] = Conversation(owner)
            conversation = conversations.get(session_id)
            if conversation is None or conversation.owner != owner:
                raise fail(404, "SESSION_NOT_FOUND", "This conversation is unavailable. Start a new one.")
            conversation.last_used = current
            return session_id, conversation

    def state(session_id: UUID, conversation: Conversation) -> dict:
        return {
            "success": True,
            "message": "Assistant response ready",
            "data": {
                "session_id": str(session_id), "revision": conversation.revision,
                "reply": conversation.last_reply,
                "approval_pending": conversation.session.approval_pending,
                "customer_selection_pending": conversation.session.customer_selection is not None,
                "workflow_steps_remaining": len(conversation.session.remaining_steps),
            },
        }

    @app.post("/api/v1/assistant/chat")
    def chat(request: ChatRequest, authorization: str | None = Header(default=None)):
        if request.session_id is None and request.revision != 0:
            raise fail(409, "STALE_REVISION", "Start a new conversation at revision 0.")
        manager, owner = authenticate(authorization)
        session_id, conversation = get_conversation(request.session_id, owner)
        with conversation.lock:
            if request.revision != conversation.revision:
                raise fail(409, "STALE_REVISION", "Read the latest conversation before retrying.")
            if conversation.revision >= 50:
                raise fail(409, "SESSION_LIMIT", "Start a new conversation to continue.")
            try:
                with create_gemini_client() as client:
                    conversation.revision += 1
                    conversation.last_reply = conversation.session.respond(
                        request.message, client, manager, signed_in=True,
                    )
            except SystemExit as error:
                raise fail(503, "ASSISTANT_UNAVAILABLE", "The assistant model is not configured.") from error
            return state(session_id, conversation)

    @app.get("/api/v1/assistant/chat/{session_id}")
    def get_chat(session_id: UUID, authorization: str | None = Header(default=None)):
        _, owner = authenticate(authorization)
        _, conversation = get_conversation(session_id, owner)
        with conversation.lock:
            return state(session_id, conversation)

    return app


load_dotenv(Path(__file__).with_name(".env"))
app = create_app()
