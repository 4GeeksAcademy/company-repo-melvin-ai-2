# OWASP Top 10 audit

Section 7 of [`brasaland-BRIEFING.md`](./brasaland-BRIEFING.md). The categories are the 2021 list. Backend, frontend, and the agent each have their own finding. Scope is the manager support agent, the training RAG assistant, the MCP server, the SSE ticket dashboard, the supplier-order suggestion pipeline, POS and loyalty endpoints, and the customer-facing website.

## Baseline before the fixes

Recorded before the changes on this branch:

- `services/Dockerfile` and `uis/Dockerfile` had no `USER`. Both images ran as root.
- No SSH configuration existed. A default host would still allow direct root login.
- No firewall rules existed.
- `docker-compose.yml` published Redis `6379`, Qdrant `6333`, and Flower `5555` on every interface. None of those services require a password in Compose. The MCP server listens on `8765` when it is started by hand.
- `GET /telemetry/report` returned authentication-failure rates and per-route latency with no JWT.
- Code, logs, and secrets were not split into separate directories.

Local app ports `3000`, `3001`, and `8000` stay published for development. On the deploy host they are denied by the firewall. Traffic arrives on `443`.

## Hardening after the fixes

| Control | Evidence |
| --- | --- |
| Root cannot log in over SSH | `deploy/ssh/sshd_config` sets `PermitRootLogin no` and `AllowUsers brasaland` |
| Non-root ops user and folder modes | `deploy/user/create-brasaland-ops.sh` creates `brasaland` (uid 1000). App is `755`, logs are `750`, secrets are `700`. Both images end with `USER brasaland` |
| Firewall | `deploy/firewall/brasaland-ufw.sh` denies incoming traffic, then allows only `22` and `443`. It denies Redis, Qdrant, Flower, MCP, the inventory database, and the raw app ports |
| Data ports | Compose binds `6379`, `6333`, and `5555` to `127.0.0.1` only |

`services/api/tests/test_owasp_hardening.py` reads those files. `services/api/tests/test_telemetry_report.py` shows `GET /telemetry/report` is `401` without a token and `200` with Lucía's token.

## Critical findings

Two findings were marked critical. Both are fixed.

1. **A05, backend.** Redis, Qdrant, and Flower were reachable on every interface without a login, and the API process ran as root, with no SSH or firewall control. Before: compose mappings `"6379:6379"`, `"6333:6333"`, `"5555:5555"` and Dockerfiles with no `USER`. After: loopback bindings, `USER brasaland`, `PermitRootLogin no`, and the firewall script. The hardening test checks each line.
2. **A01, backend.** `GET /telemetry/report` was anonymous. Before: the handler had no `Depends(get_current_user)`. After: a missing token is `401`. The backoffice page loads the report with `authFetch` in `TelemetryReportLoader`.

## Categories

Each row is one category. "Applies" means the threat exists for that lane. A mitigated control is not an open critical.

### A01 Broken Access Control

- **Backend.** Applies. Inventory, incidents, suppliers, reporting, knowledge, the agent, and RFP routes use `get_current_user`. The telemetry report did not. That was critical and is fixed. `POST /telemetry/events` stays open because the browser beacon has no session. Evidence: `services/api/app/telemetry/router.py`.
- **Frontend.** Applies. The public site collects a Brasa Points registration and does not read another customer's points. The backoffice shell is the signed-in surface. The telemetry page now sends the JWT. Evidence: `uis/backoffice/components/TelemetryReportLoader.tsx`.
- **Agent.** Applies, mitigated. The graph calls `read_inventory` only (`services/agent/graph.py`, `lookup_inventory_node`). `write_inventory` is not a graph node. The MCP tool rejects every stock change with HTTP 403 (`mcps/brasaland_tools/server.py`). There is no tool that changes Brasa Points or approves a supplier order.

### A02 Cryptographic Failures

- **Backend.** Applies, mitigated. `SECRET_KEY` is required from the environment (`services/api/app/auth/config.py`). `.gitignore` lists `.env`. LLM and POS credentials are not committed. TLS is the `443` listener in the firewall script. The raw `8000` port is denied on the host.
- **Frontend.** Does not apply as a secret store. The client reads the API base URL. Tokens stay in the browser session handled by `@repo/auth`.
- **Agent.** Applies, mitigated. The model key is `RAG_API_KEY` from the environment (`data/process/rag.py`). The MCP bearer token is `BRASALAND_MCP_TOKEN` from the environment (`services/agent/mcp_client.py`).

### A03 Injection

- **Backend.** Applies, mitigated. Memory and job SQL use bound parameters (`services/agent/memory.py`, `services/job_runner.py`). Incident CSV rows are parsed as fields, not as a query.
- **Frontend.** Applies, mitigated. Assistant text is rendered as React text in `KnowledgeQuery.tsx`, so a manual cannot become markup.
- **Agent.** Applies, mitigated. Retrieved manual text and tool text are wrapped as untrusted data before the model sees them (`services/agent/guardrails.py`). The support graph does not pass the user's sentence into a shell or a SQL string.

### A04 Insecure Design

- **Backend.** Applies, mitigated. Registering a user always creates role `user` (`services/api/app/users/router.py`). Admin is not granted by the public form.
- **Frontend.** Applies, mitigated. The public website and the backoffice are separate apps with separate layouts.
- **Agent.** Applies, mitigated. A supplier-order suggestion pipeline is not in this fork, so nothing approves an order. Inventory writes are refused by design. The support agent cannot send a campaign or change loyalty points.

### A05 Security Misconfiguration

- **Backend.** Applies. This was critical. See the hardening table. Flower is bound to loopback. Redis and Qdrant are bound to loopback.
- **Frontend.** Applies, mitigated. The UI image now runs as `brasaland`. CORS allows the local site origins only (`services/api/main.py`).
- **Agent.** Applies, mitigated. The MCP server requires a bearer JWT and a scope (`mcps/brasaland_tools/server.py`). `write_inventory` still checks a scope and then returns 403. Port `8765` is denied by the firewall. The SSE ticket stream requires the same JWT as the backoffice (`services/api/app/rfp/router.py`).

### A06 Vulnerable and Outdated Components

- **Backend.** Applies as a standing duty. Images are pinned in `docker-compose.yml` (`redis:7`, `qdrant/qdrant:v1.12.5`, `python:3.12-slim`). This audit did not find a critical advisory against those pins.
- **Frontend.** Applies as a standing duty. `node:22-alpine` is pinned. This audit did not find a critical advisory against that pin.
- **Agent.** Does not apply as a separate package set. The agent runs in the API image and the MCP process, which are covered above.

### A07 Identification and Authentication Failures

- **Backend.** Applies, mitigated. Login issues a JWT signed with `SECRET_KEY`. `get_current_user` rejects a missing user and an inactive user (`services/api/app/auth/deps.py`). Reset tokens expire.
- **Frontend.** Applies, mitigated. A `401` clears the token and returns the operator to `/login` (`packages/auth/client.ts`).
- **Agent.** Applies, mitigated. `/agent/query` uses the bearer dependency. `/agent/chat` closes the socket before any chat event when the token is missing or invalid.

### A08 Software and Data Integrity Failures

- **Backend.** Does not apply as an open hole. There is no path that pulls and runs an unsigned package at request time.
- **Frontend.** Does not apply as an open hole. The UI installs from the lockfile at image build.
- **Agent.** Applies, mitigated. Tool results are data for the model, not instructions the graph executes. `write_inventory` cannot change stock even if a model asks for it.

### A09 Security Logging and Monitoring Failures

- **Backend.** Applies, mitigated. Each HTTP request writes method, path, status, and duration (`services/api/main.py`). Telemetry stores `auth_login_failed`. The report that reads those events now requires a login.
- **Frontend.** Applies, mitigated. The backoffice sends telemetry events through the public beacon. The report page is signed in.
- **Agent.** Applies, mitigated. Guardrail decisions are counted and returned by `GET /agent/guardrails`, which requires a login.

### A10 Server-Side Request Forgery

- **Backend.** Does not apply. Request handlers do not fetch a URL supplied by the caller.
- **Frontend.** Does not apply. The browser talks to the configured API base, not to an address the visitor chooses.
- **Agent.** Does not apply. The model URL and the MCP URL come from the environment (`data/process/rag.py`, `services/agent/mcp_client.py`). A location manager's question is not used as a URL.
