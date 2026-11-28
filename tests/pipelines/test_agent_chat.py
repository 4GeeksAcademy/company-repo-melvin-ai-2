"""The support chat uses a WebSocket and the same JWT as the backoffice."""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

ROOT = Path(__file__).resolve().parents[2]
API = ROOT / "services" / "api"
for path in (ROOT, API):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.agent.chat import GenerationAborted, hub  # noqa: E402
from tests.factories import LUCIA_EMAIL, LUCIA_PASSWORD, create_lucia, issue_token  # noqa: E402


@pytest.fixture
def chat_client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'chat.db'}")
    monkeypatch.setattr("app.auth.store.AUTH_DB_PATH", tmp_path / "auth.json")
    import app.inventory.db as inventory_db

    inventory_db._engine = None
    monkeypatch.setattr("main.count_suppliers", lambda: 1)
    monkeypatch.setattr("main.seed_auth_if_empty", lambda: "skipped")
    monkeypatch.setattr("main.init_inventory_db", lambda: "skipped")
    monkeypatch.setattr("main.ensure_telemetry_table", lambda: None)

    class _QuietBroker:
        def connection_or_acquire(self):
            return self

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ensure_connection(self, max_retries=1):
            return None

    import services.celery_app as celery_app_mod

    monkeypatch.setattr(celery_app_mod, "app", _QuietBroker())
    hub.reset()
    from main import app

    with TestClient(app) as client:
        yield client
    hub.reset()
    inventory_db._engine = None


def _token(client: TestClient) -> str:
    create_lucia()
    return issue_token(client, LUCIA_EMAIL, LUCIA_PASSWORD)


def _read(ws, timeout: float = 3):
    holder: dict = {}

    def pull() -> None:
        try:
            holder["frame"] = ws.receive_json()
        except Exception as exc:  # pragma: no cover - asserted by the caller
            holder["error"] = exc

    thread = threading.Thread(target=pull, daemon=True)
    thread.start()
    thread.join(timeout)
    if "error" in holder:
        raise holder["error"]
    if "frame" not in holder:
        raise AssertionError("no chat event")
    return holder["frame"]


def test_a_missing_token_receives_no_chat_event(chat_client: TestClient):
    with chat_client.websocket_connect("/agent/chat") as ws:
        ws.send_json({"event": "hello"})
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_a_question_streams_tokens_then_completes(chat_client: TestClient, monkeypatch):
    def answer(_session, _question, on_token, _cancel):
        on_token("For")
        on_token(" the waste report")
        return "For the waste report"

    monkeypatch.setattr("app.agent.chat.run_turn", answer)
    token = _token(chat_client)
    with chat_client.websocket_connect(f"/agent/chat?token={token}&session_id=chat_0044") as ws:
        snapshot = _read(ws)
        assert snapshot["event"] == "session_snapshot"
        assert snapshot["data"]["session_id"] == "chat_0044"
        assert snapshot["data"]["messages"] == []
        ws.send_json({"event": "user_message", "data": {"session_id": "chat_0044", "text": "waste report"}})
        names = []
        completed = None
        for _ in range(6):
            frame = _read(ws)
            names.append(frame["event"])
            if frame["event"] == "generation_completed":
                completed = frame
                break
        assert "token_chunk" in names
        assert completed is not None
        assert completed["data"]["session_id"] == "chat_0044"
        assert completed["data"]["message_id"].startswith("msg_")


def test_an_interrupt_stops_the_current_turn(chat_client: TestClient, monkeypatch):
    calls = {"n": 0}

    def answer(_session, question, on_token, cancel):
        calls["n"] += 1
        if "Miami" in question:
            on_token("Miami")
            return "Miami"
        on_token("For")
        deadline = time.time() + 2
        while time.time() < deadline:
            if cancel.is_set():
                raise GenerationAborted()
            time.sleep(0.01)
        on_token(" more")
        return "For more"

    monkeypatch.setattr("app.agent.chat.run_turn", answer)
    token = _token(chat_client)
    with chat_client.websocket_connect(f"/agent/chat?token={token}&session_id=chat_0044") as ws:
        assert _read(ws)["event"] == "session_snapshot"
        ws.send_json({"event": "user_message", "data": {"session_id": "chat_0044", "text": "waste report"}})
        tokens = []
        interrupted = None
        completed = None
        sent = False
        for _ in range(8):
            frame = _read(ws)
            if frame["event"] == "token_chunk":
                tokens.append(frame["data"]["token"])
                if not sent:
                    ws.send_json(
                        {
                            "event": "interrupt_requested",
                            "data": {"session_id": "chat_0044", "new_input": "wait, I asked about the Miami location"},
                        }
                    )
                    sent = True
            elif frame["event"] == "generation_interrupted":
                interrupted = frame
            elif frame["event"] == "generation_completed":
                completed = frame
                break
        assert tokens[0] == "For"
        assert " more" not in tokens
        assert interrupted is not None
        assert interrupted["data"]["status"] == "interrupted"
        assert completed is not None
        assert "Miami" in tokens
        assert calls["n"] == 2


def test_reconnecting_restores_the_same_session(chat_client: TestClient, monkeypatch):
    calls = {"n": 0}

    def answer(_session, _question, on_token, _cancel):
        calls["n"] += 1
        on_token("Stored")
        return "Stored"

    monkeypatch.setattr("app.agent.chat.run_turn", answer)
    token = _token(chat_client)
    url = f"/agent/chat?token={token}&session_id=chat_0044"
    with chat_client.websocket_connect(url) as ws:
        assert _read(ws)["event"] == "session_snapshot"
        ws.send_json({"event": "user_message", "data": {"session_id": "chat_0044", "text": "waste report"}})
        while True:
            if _read(ws)["event"] == "generation_completed":
                break
    with chat_client.websocket_connect(url) as ws:
        snapshot = _read(ws)
    assert snapshot["event"] == "session_snapshot"
    texts = [message["text"] for message in snapshot["data"]["messages"]]
    assert "waste report" in texts
    assert "Stored" in texts
    assert calls["n"] == 1


def test_a_second_socket_hears_the_same_tokens(chat_client: TestClient, monkeypatch):
    started = threading.Event()

    def answer(_session, _question, on_token, _cancel):
        started.wait(2)
        on_token("Shared")
        return "Shared"

    monkeypatch.setattr("app.agent.chat.run_turn", answer)
    token = _token(chat_client)
    url = f"/agent/chat?token={token}&session_id=chat_0044"
    with chat_client.websocket_connect(url) as first, chat_client.websocket_connect(url) as second:
        assert _read(first)["event"] == "session_snapshot"
        assert _read(second)["event"] == "session_snapshot"
        first.send_json({"event": "user_message", "data": {"session_id": "chat_0044", "text": "waste report"}})
        started.set()
        seen = []
        for _ in range(6):
            frame = _read(second)
            seen.append(frame["event"])
            if frame["event"] == "token_chunk":
                assert frame["data"]["token"] == "Shared"
                break
        assert "token_chunk" in seen
