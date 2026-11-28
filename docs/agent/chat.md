# Manager support chat

Location managers talk to the existing support agent on `/knowledge`. The socket is `WS /agent/chat`.

The session is `session_id`, `agent_id` `manager_support`, `user_id`, `location_id`, `status` (`active`, `interrupted`, `closed`), and `created_at`. `session_id` is the LangGraph `thread_id`. The channel is `chat.<session_id>`.

The same backoffice JWT is required. The browser sends it as `?token=` because it cannot set `Authorization` on the handshake. A missing or invalid token closes the socket and no chat event is sent.

Events:

- `session_snapshot` — sent on connect, before any new token. `messages` is the conversation so far.
- `user_message` — `{session_id, text}`
- `token_chunk` — `{session_id, token, sequence}`
- `interrupt_requested` — `{session_id, new_input}`
- `generation_interrupted` — `{session_id, message_id, status}` with `status` `interrupted`
- `generation_completed` — `{session_id, message_id}`

A dropped socket waits 1s, then 2s, 4s, 8s, 16s, and then 30s. It reconnects with the same `session_id` and applies the snapshot before any new token.

## Why a WebSocket

The manager has to send a correction while tokens are still arriving. SSE only carries server events, so it cannot take that correction.

## Who hears a reply

One producer runs the agent for a turn and publishes on `chat.<session_id>`. Each socket only consumes that channel. A second viewer on the same session sees the same events and does not start a second run.

## Interrupt

Stopping a reply cancels that generation. It is not a LangGraph `interrupt()`. Tokens already shown stay on the message, and that message is marked `interrupted`. The next text is a new turn on the same session.
