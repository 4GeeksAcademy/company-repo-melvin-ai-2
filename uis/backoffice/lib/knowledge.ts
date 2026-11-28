import { getBrasalandApiBase } from "@repo/auth";

const SESSION_KEY = "brasaland.chat.session";

export type ChatLine = {
  message_id: string;
  role: "user" | "assistant";
  text: string;
  status: string;
};

export type ChatFrame = {
  event: string;
  data: {
    session_id?: string;
    token?: string;
    sequence?: number;
    text?: string;
    new_input?: string;
    message_id?: string;
    status?: string;
    messages?: ChatLine[];
  };
};

export function chatSessionId(): string {
  const existing = window.sessionStorage.getItem(SESSION_KEY);
  if (existing) return existing;
  const created = `chat_${crypto.randomUUID().replace(/-/g, "").slice(0, 8)}`;
  window.sessionStorage.setItem(SESSION_KEY, created);
  return created;
}

export function chatSocketUrl(sessionId: string, token: string): string {
  const base = getBrasalandApiBase().replace(/^http/, "ws");
  const params = new URLSearchParams({ token, session_id: sessionId });
  return `${base}/agent/chat?${params.toString()}`;
}

export function nextChatBackoffMs(attempt: number): number {
  return Math.min(1000 * 2 ** attempt, 30000);
}

export function applyChatEvent(lines: ChatLine[], frame: ChatFrame): ChatLine[] {
  if (frame.event === "user_message") {
    const text = String(frame.data.text ?? "");
    return [
      ...lines,
      {
        message_id: `user-${lines.length + 1}`,
        role: "user",
        text,
        status: "complete",
      },
      {
        message_id: `assistant-${lines.length + 2}`,
        role: "assistant",
        text: "",
        status: "active",
      },
    ];
  }
  if (frame.event === "token_chunk") {
    const token = String(frame.data.token ?? "");
    const copy = lines.map((line) => ({ ...line }));
    for (let index = copy.length - 1; index >= 0; index -= 1) {
      const line = copy[index];
      if (line.role === "assistant" && line.status === "active") {
        copy[index] = { ...line, text: line.text + token };
        return copy;
      }
    }
    return [
      ...copy,
      {
        message_id: "assistant-live",
        role: "assistant",
        text: token,
        status: "active",
      },
    ];
  }
  if (frame.event === "generation_interrupted" || frame.event === "generation_completed") {
    const messageId = String(frame.data.message_id ?? "");
    const status = frame.event === "generation_interrupted" ? "interrupted" : "complete";
    let marked = false;
    return lines.map((line) => {
      if (marked || line.role !== "assistant") return line;
      if (line.message_id === messageId || line.status === "active") {
        marked = true;
        return { ...line, message_id: messageId || line.message_id, status };
      }
      return line;
    });
  }
  return lines;
}
