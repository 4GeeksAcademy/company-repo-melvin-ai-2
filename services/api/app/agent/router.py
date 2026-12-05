"""Ask the compiled support agent. This module does not search or generate."""

from __future__ import annotations

import asyncio
import logging
import queue
import sys
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[4]
SERVICES = ROOT / "services"
for path in (str(ROOT), str(SERVICES)):
    if path not in sys.path:
        sys.path.insert(0, path)

from agent.graph import run_agent  # noqa: E402
from services.agent.guardrails import summary as guardrail_summary  # noqa: E402
from app.agent.chat import (  # noqa: E402
    begin_turn,
    hub,
    new_session_id,
    request_interrupt,
    snapshot_event,
)
from app.agent.limits import query_limiter  # noqa: E402
from app.auth.deps import get_current_user  # noqa: E402
from app.auth.tokens import user_id_from_token  # noqa: E402
from app.users import service as users_service  # noqa: E402

logger = logging.getLogger("brasaland.agent")
router = APIRouter(prefix="/agent", tags=["support-agent"])

UNAVAILABLE = (
    "The knowledge assistant is unavailable. Try again or contact hello@brasaland.com."
)


class AgentQuestion(BaseModel):
    question: str = Field(max_length=500)
    thread_id: str | None = None


class AgentAnswer(BaseModel):
    answer: str
    thread_id: str


class GuardrailSummary(BaseModel):
    structural: int
    content: int
    security: int
    guardrails: dict[str, int]


@router.get("/guardrails", response_model=GuardrailSummary)
def read_guardrails(_user=Depends(get_current_user)) -> GuardrailSummary:
    """Counts for this process: structural, content, and security."""
    return GuardrailSummary(**guardrail_summary())


@router.post("/query", response_model=AgentAnswer)
def ask_agent(body: AgentQuestion, _user=Depends(get_current_user)) -> AgentAnswer:
    user_id = str(_user["id"])
    if not query_limiter.allow(user_id):
        raise HTTPException(
            status_code=429,
            detail="Too many questions. Wait a minute and try again.",
        )
    try:
        result = run_agent(body.question, thread_id=body.thread_id)
    except Exception:
        logger.exception("Support agent failed")
        raise HTTPException(status_code=503, detail=UNAVAILABLE) from None
    if result.get("error"):
        raise HTTPException(status_code=400, detail=str(result["error"]))
    steps = [
        step.get("node")
        for step in (result.get("trace") or [])
        if isinstance(step, dict)
    ]
    logger.info(
        "agent decision user_id=%s thread_id=%s steps=%s",
        user_id,
        result.get("thread_id"),
        ",".join(str(step) for step in steps),
    )
    return AgentAnswer(
        answer=str(result.get("answer") or ""),
        thread_id=str(result.get("thread_id") or ""),
    )


def _user_from_token(token: str) -> dict | None:
    try:
        user_id = user_id_from_token(token)
    except ValueError:
        return None
    user = users_service.get_user_by_id(user_id)
    if user is None or not user.get("is_active", True):
        return None
    return user


@router.websocket("/chat")
async def agent_chat(websocket: WebSocket) -> None:
    """One live conversation with the manager support agent."""
    await websocket.accept()
    token = websocket.query_params.get("token") or ""
    session_id = websocket.query_params.get("session_id") or ""
    location_id = websocket.query_params.get("location_id") or ""
    if not token:
        try:
            first = await asyncio.wait_for(websocket.receive_json(), timeout=5)
        except (asyncio.TimeoutError, WebSocketDisconnect, ValueError):
            await websocket.close(code=1008)
            return
        if isinstance(first, dict) and first.get("event") == "auth":
            data = first.get("data") or {}
            token = str(data.get("token") or "")
            session_id = session_id or str(data.get("session_id") or "")
            location_id = location_id or str(data.get("location_id") or "")
    user = _user_from_token(token)
    if user is None:
        await websocket.close(code=1008)
        return
    if not session_id:
        session_id = new_session_id()
    session = hub.open_session(
        session_id,
        str(user["id"]),
        location_id,
        datetime.now(timezone.utc).isoformat(),
    )
    if session.user_id != str(user["id"]):
        await websocket.close(code=1008)
        return
    subscriber = hub.subscribe(session)
    if session.status == "closed":
        session.status = "active"
    await websocket.send_json(snapshot_event(session))

    async def pump() -> None:
        while True:
            try:
                event = await asyncio.to_thread(subscriber.get, True, 0.5)
            except queue.Empty:
                continue
            await websocket.send_json(event)

    sender = asyncio.create_task(pump())
    try:
        while True:
            incoming = await websocket.receive_json()
            if not isinstance(incoming, dict):
                continue
            event = incoming.get("event")
            data = incoming.get("data") or {}
            if event == "user_message":
                begin_turn(session, str(data.get("text") or ""), hub.publish)
            elif event == "interrupt_requested":
                request_interrupt(session, str(data.get("new_input") or ""), hub.publish)
    except WebSocketDisconnect:
        return
    finally:
        sender.cancel()
        hub.unsubscribe(session, subscriber)
        if not session._subscribers and session._cancel is None and session.status != "interrupted":
            session.status = "closed"
