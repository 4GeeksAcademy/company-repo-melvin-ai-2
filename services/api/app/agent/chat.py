"""Live chat for the manager support agent.

One producer publishes on `chat.<session_id>`. Each WebSocket only consumes
that channel. The agent's tools and memory are unchanged.
"""

from __future__ import annotations

import json
import queue
import threading
import urllib.request
import uuid
from dataclasses import dataclass, field

from data.pipelines.rag import chat_complete, token_listener
from data.process.rag import model_settings

AGENT_ID = "manager_support"


class GenerationAborted(Exception):
    """The location manager redirected this turn before it finished."""


@dataclass
class ChatMessage:
    message_id: str
    role: str
    text: str
    status: str


@dataclass
class ChatSession:
    session_id: str
    user_id: str
    location_id: str
    created_at: str
    agent_id: str = AGENT_ID
    status: str = "active"
    messages: list[ChatMessage] = field(default_factory=list)
    sequence: int = 0
    _turn: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _subscribers: list[queue.Queue] = field(default_factory=list)
    _cancel: threading.Event | None = None
    _redirect: str = ""

    def public(self) -> dict:
        return {
            "session_id": self.session_id,
            "agent_id": self.agent_id,
            "user_id": self.user_id,
            "location_id": self.location_id,
            "status": self.status,
            "created_at": self.created_at,
        }


class ChatHub:
    def __init__(self) -> None:
        self._sessions: dict[str, ChatSession] = {}
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._sessions.clear()

    def open_session(self, session_id: str, user_id: str, location_id: str, created_at: str) -> ChatSession:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                session = ChatSession(
                    session_id=session_id,
                    user_id=user_id,
                    location_id=location_id,
                    created_at=created_at,
                )
                self._sessions[session_id] = session
            return session

    def subscribe(self, session: ChatSession) -> queue.Queue:
        subscriber: queue.Queue = queue.Queue()
        with session._lock:
            session._subscribers.append(subscriber)
        return subscriber

    def unsubscribe(self, session: ChatSession, subscriber: queue.Queue) -> None:
        with session._lock:
            if subscriber in session._subscribers:
                session._subscribers.remove(subscriber)

    def publish(self, session: ChatSession, event: str, data: dict) -> None:
        payload = {"event": event, "data": data}
        with session._lock:
            subscribers = list(session._subscribers)
        for subscriber in subscribers:
            subscriber.put(payload)


hub = ChatHub()


def new_session_id() -> str:
    return f"chat_{uuid.uuid4().hex[:8]}"


def new_message_id(session: ChatSession) -> str:
    session._turn += 1
    return f"msg_{session._turn:04d}"


def snapshot_event(session: ChatSession) -> dict:
    return {
        "event": "session_snapshot",
        "data": {
            "session_id": session.session_id,
            "messages": [
                {
                    "message_id": message.message_id,
                    "role": message.role,
                    "text": message.text,
                    "status": message.status,
                }
                for message in session.messages
            ],
        },
    }


class _AnswerTap:
    """Show the location manager the answer text, not the memory JSON around it."""

    def __init__(self) -> None:
        self.raw = ""
        self.emitted = ""

    def push(self, piece: str) -> str:
        self.raw += piece
        visible = _visible_answer(self.raw)
        fresh = visible[len(self.emitted) :]
        self.emitted = visible
        return fresh


def _visible_answer(raw: str) -> str:
    stripped = raw.lstrip()
    if not stripped.startswith("{"):
        return raw
    key = '"answer"'
    found = raw.find(key)
    if found < 0:
        return ""
    colon = raw.find(":", found + len(key))
    if colon < 0:
        return ""
    rest = raw[colon + 1 :].lstrip()
    if not rest.startswith('"'):
        return ""
    chars: list[str] = []
    index = 1
    while index < len(rest):
        char = rest[index]
        if char == "\\":
            if index + 1 >= len(rest):
                break
            chars.append(rest[index + 1])
            index += 2
            continue
        if char == '"':
            return "".join(chars)
        chars.append(char)
        index += 1
    return "".join(chars)


def _emit_words(text: str, on_token, cancel: threading.Event) -> None:
    if not text:
        return
    parts = text.split(" ")
    for index, part in enumerate(parts):
        if cancel.is_set():
            raise GenerationAborted()
        on_token(part if index == 0 else f" {part}")


def stream_model(system: str, user: str, on_token, cancel: threading.Event) -> str:
    """Read the generation model as a stream. A cancel closes that read."""
    settings = model_settings()
    body = json.dumps(
        {
            "model": settings.generation_model,
            "temperature": 0,
            "stream": True,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{settings.base_url}/chat/completions",
        data=body,
        headers={
            "Authorization": f"Bearer {settings.api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    tap = _AnswerTap()
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            for raw_line in response:
                if cancel.is_set():
                    raise GenerationAborted()
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    payload = json.loads(data)
                except json.JSONDecodeError:
                    continue
                choices = payload.get("choices") or []
                if not choices:
                    continue
                delta = (choices[0].get("delta") or {}).get("content") or ""
                if not delta:
                    continue
                fresh = tap.push(delta)
                if fresh:
                    on_token(fresh)
    except GenerationAborted:
        raise
    except Exception:
        if tap.emitted or tap.raw:
            return tap.raw or tap.emitted
        return chat_complete(system, user)
    if cancel.is_set():
        raise GenerationAborted()
    if tap.raw or tap.emitted:
        return tap.raw or tap.emitted
    return chat_complete(system, user)


def run_turn(session: ChatSession, question: str, on_token, cancel: threading.Event) -> str:
    """Run the existing support agent. Tokens leave through `on_token`."""
    from agent.graph import run_agent

    emitted: list[str] = []

    def listener(system: str, user: str) -> str:
        return stream_model(system, user, _take, cancel)

    def _take(token: str) -> None:
        if cancel.is_set():
            raise GenerationAborted()
        emitted.append(token)
        on_token(token)

    handle = token_listener.set(listener)
    try:
        result = run_agent(question, thread_id=session.session_id)
    except GenerationAborted:
        raise
    finally:
        token_listener.reset(handle)
    if cancel.is_set():
        raise GenerationAborted()
    answer = str(result.get("answer") or "")
    already = "".join(emitted)
    if answer.startswith(already):
        _emit_words(answer[len(already) :], on_token, cancel)
    elif not already:
        _emit_words(answer, on_token, cancel)
    return answer


def begin_turn(session: ChatSession, question: str, publish) -> None:
    """Start one assistant turn. A second call cancels the turn already running."""
    text = question.strip()
    if not text:
        return
    with session._lock:
        if session._cancel is not None:
            session._cancel.set()
        cancel = threading.Event()
        session._cancel = cancel
        session.status = "active"
        user_message = ChatMessage(new_message_id(session), "user", text, "complete")
        assistant = ChatMessage(new_message_id(session), "assistant", "", "active")
        session.messages.append(user_message)
        session.messages.append(assistant)
        message_id = assistant.message_id

    publish(
        session,
        "user_message",
        {"session_id": session.session_id, "text": text},
    )

    def on_token(token: str) -> None:
        if cancel.is_set():
            raise GenerationAborted()
        with session._lock:
            session.sequence += 1
            sequence = session.sequence
            for message in session.messages:
                if message.message_id == message_id:
                    message.text += token
                    break
        publish(
            session,
            "token_chunk",
            {"session_id": session.session_id, "token": token, "sequence": sequence},
        )

    def worker() -> None:
        aborted = False
        try:
            run_turn(session, text, on_token, cancel)
        except GenerationAborted:
            aborted = True
        except Exception:
            if not cancel.is_set():
                on_token(" The knowledge assistant is unavailable. Try again or contact hello@brasaland.com.")
        if cancel.is_set() or aborted:
            with session._lock:
                session.status = "interrupted"
                redirect = session._redirect
                session._redirect = ""
                if session._cancel is cancel:
                    session._cancel = None
                for message in session.messages:
                    if message.message_id == message_id:
                        message.status = "interrupted"
            publish(
                session,
                "generation_interrupted",
                {
                    "session_id": session.session_id,
                    "message_id": message_id,
                    "status": "interrupted",
                },
            )
            if redirect:
                begin_turn(session, redirect, publish)
            return
        with session._lock:
            session.status = "active"
            if session._cancel is cancel:
                session._cancel = None
            for message in session.messages:
                if message.message_id == message_id:
                    message.status = "complete"
        publish(
            session,
            "generation_completed",
            {"session_id": session.session_id, "message_id": message_id},
        )

    threading.Thread(target=worker, daemon=True).start()


def request_interrupt(session: ChatSession, new_input: str, publish) -> None:
    """Stop the tokens for this turn, keep the partial reply, then start the next one."""
    redirected = new_input.strip()
    with session._lock:
        cancel = session._cancel
        running = cancel is not None and not cancel.is_set()
        if running:
            session._redirect = redirected
            cancel.set()
            return
    if redirected:
        begin_turn(session, redirected, publish)
