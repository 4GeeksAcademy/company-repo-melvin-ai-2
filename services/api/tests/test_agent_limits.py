"""The support agent route logs its decision and stops a cost loop."""

from __future__ import annotations

import logging


def test_too_many_questions_stop_before_another_model_call(client, lucia_token, monkeypatch, caplog):
    from app.agent.limits import query_limiter

    query_limiter.limit = 2
    query_limiter.reset()
    monkeypatch.setattr(
        "app.agent.router.run_agent",
        lambda question, thread_id=None: {
            "answer": "Medellin Centro files the waste report in kilograms.",
            "thread_id": thread_id or "thread-1",
            "trace": [{"node": "screen_input", "output": "question accepted"}],
        },
    )
    headers = {"Authorization": f"Bearer {lucia_token}"}
    body = {"question": "Where does Medellin Centro file the waste report?"}
    caplog.set_level(logging.INFO, logger="brasaland.agent")
    first = client.post("/agent/query", json=body, headers=headers)
    second = client.post("/agent/query", json=body, headers=headers)
    third = client.post("/agent/query", json=body, headers=headers)
    query_limiter.limit = 8
    query_limiter.reset()

    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 429
    assert third.json()["detail"] == "Too many questions. Wait a minute and try again."
    assert any(
        "agent decision" in record.message and "screen_input" in record.message
        for record in caplog.records
    )
