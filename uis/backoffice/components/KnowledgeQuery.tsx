"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { clearToken, getToken } from "@repo/auth";
import {
  applyChatEvent,
  chatSessionId,
  chatSocketUrl,
  nextChatBackoffMs,
  type ChatFrame,
  type ChatLine,
} from "@/lib/knowledge";

export function KnowledgeQuery() {
  const [lines, setLines] = useState<ChatLine[]>([]);
  const [question, setQuestion] = useState("");
  const [error, setError] = useState("");
  const [live, setLive] = useState(false);
  const [ready, setReady] = useState(false);
  const socketRef = useRef<WebSocket | null>(null);
  const readyRef = useRef(false);

  useEffect(() => {
    let stopped = false;
    let attempt = 0;
    let timer = 0;
    const sessionId = chatSessionId();

    const connect = () => {
      if (stopped) return;
      const token = getToken();
      if (!token) {
        window.location.assign("/login");
        return;
      }
      readyRef.current = false;
      setReady(false);
      const socket = new WebSocket(chatSocketUrl(sessionId, token));
      socketRef.current = socket;
      socket.onopen = () => {
        attempt = 0;
        setLive(true);
        setError("");
      };
      socket.onmessage = (message) => {
        let frame: ChatFrame;
        try {
          frame = JSON.parse(String(message.data)) as ChatFrame;
        } catch {
          return;
        }
        if (frame.event === "session_snapshot") {
          readyRef.current = true;
          setReady(true);
          setLines(frame.data.messages ?? []);
          return;
        }
        if (!readyRef.current) return;
        setLines((current) => applyChatEvent(current, frame));
      };
      socket.onclose = (event) => {
        setLive(false);
        readyRef.current = false;
        setReady(false);
        if (stopped) return;
        if (event.code === 1008) {
          clearToken();
          window.location.assign("/login");
          return;
        }
        const wait = nextChatBackoffMs(attempt);
        attempt += 1;
        setError("Reconnecting to the support agent.");
        timer = window.setTimeout(connect, wait);
      };
    };

    connect();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
      socketRef.current?.close();
    };
  }, []);

  const answering = lines.some((line) => line.role === "assistant" && line.status === "active");

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = question.trim();
    const socket = socketRef.current;
    if (!text || !ready || !socket || socket.readyState !== WebSocket.OPEN) return;
    const sessionId = chatSessionId();
    const payload = answering
      ? { event: "interrupt_requested", data: { session_id: sessionId, new_input: text } }
      : { event: "user_message", data: { session_id: sessionId, text } };
    socket.send(JSON.stringify(payload));
    setQuestion("");
    setError("");
  }

  return (
    <section className="knowledge-query">
      <h1>Manual assistant</h1>
      <p>Ask about a Brasaland manual, a ticket, or stock. The reply arrives as it is written.</p>
      <div aria-live="polite" className="knowledge-thread">
        {lines.map((line) => (
          <article className={line.role === "user" ? "knowledge-user" : "knowledge-answer"} key={line.message_id}>
            <p>{line.text}</p>
            {line.status === "interrupted" ? <p className="knowledge-note">Interrupted</p> : null}
          </article>
        ))}
      </div>
      <form onSubmit={onSubmit}>
        <label htmlFor="knowledge-question">Question</label>
        <textarea
          id="knowledge-question"
          name="question"
          rows={4}
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
        />
        <button disabled={!ready || !live} type="submit">
          {answering ? "Interrupt" : "Ask"}
        </button>
      </form>
      {error ? <p role="alert">{error}</p> : null}
    </section>
  );
}
