# NIST security practices

This report follows section 6 of [`brasaland-BRIEFING.md`](./brasaland-BRIEFING.md). Colombia's Law 1581 of 2012 and Florida's Information Protection Act both apply. Brasaland does not handle health data. The sensitive data is Brasa Points customer information, payment data, and employee data.

A personal-data incident is reported to the Superintendencia de Industria y Comercio as promptly as possible, and to affected people and, when required, the Florida Attorney General within 30 days. Those deadlines live in `services/agent/controls.py`.

## Where a model receives outside text

Recorded before the protections on this branch:

| Input | Where it enters | How it is separated from instructions |
| --- | --- | --- |
| A location manager's question | `POST /agent/query` and `WS /agent/chat` | `screen_message` runs before retrieval, tools, and the model |
| A manual chunk from the knowledge base | `retrieve_context` in `services/agent/graph.py` | `isolate` wraps it as untrusted data |
| An MCP tool result | `lookup_ticket_node` and `lookup_inventory_node` | The same `isolate` wrapper |
| The training assistant's question | `POST /knowledge/query` | The manuals path uses the same system prompt and does not ask for a memory proposal |

## Inventory

| Component | What it does | Owner | Third-party control |
| --- | --- | --- | --- |
| Manager support agent | Answers operational questions | Felipe Guerrero, Operations | Nicolás Park, CTO, holds the model key in the environment |
| Training assistant (RAG) | Answers from recipes and standards | Jake Morrison, Training | Nicolás Park, CTO, holds the model key. The collection is Brasaland's |
| MCP incident and inventory tools | Reads tickets and stock. Stock writes are rejected | Backend Squad | Nicolás Park, CTO, holds `BRASALAND_MCP_TOKEN` |
| Real-time ticket dashboard | SSE of a new RFP ticket to a signed-in page | Camila Ospina, Marketing | No third-party model. The API checks the JWT |
| Supplier order suggestion pipeline | Not built in this fork | Lucía Fernández, Procurement | No model is called, so no third party is in the path |
| RFP approval workflow | Pauses each department for a signature | Camila Ospina, Marketing | Nicolás Park, CTO, holds the model key |

## Six functions

### Govern

Action: name an owner for every component above, and cite Law 1581 of 2012 and the Florida Information Protection Act, including the 30-day Florida notice. The code record is `NOTICES` in `services/agent/controls.py`.

### Identify

Action: the inventory in this report is the list of AI systems built so far, including the supplier-order pipeline that is not built yet.

### Protect

Action: `POST /agent/query` allows 8 questions a minute for each signed-in user. A further question returns 429 before the model runs. A request for another customer's Brasa Points is refused before the model runs. Manuals and tool text stay inside an untrusted data block. `SECRET_KEY` and `RAG_API_KEY` are read from the environment. `.env.example` lists the names and not live values.

### Detect

Action: each accepted `POST /agent/query` writes `agent decision` with the user, the thread, and the graph steps. Guardrail refusals already write `guardrail type=... name=...` on `brasaland.guardrails`.

### Respond

Action: a breach of Brasa Points, payment, or employee data follows the two notice deadlines in `services/agent/controls.py`. The incident manager remains the place a person records the operational ticket.

### Recover

Action: replace `SECRET_KEY` and `RAG_API_KEY` in the environment and restart. Do not put the new values in the repository. `recovery_steps()` states that sequence.

## Irreversible actions

Each of these requires a person. `agent_may_execute` returns false for all four.

| Action | Current path |
| --- | --- |
| A campaign or push to every customer | No send path exists |
| A supplier order above 2 days of average consumption | The suggestion pipeline is not built, so nothing approves an order |
| A change to someone's Brasa Points | No points-adjustment path exists. A question that asks for another customer's balance is refused |
| A change to a supplier's status | Only a signed-in person can call `PATCH /suppliers/{id}/status`. The agent has no tool for it |

The RFP approval flow already pauses for a human signature before a final document is written.

## Gaps left for a later pass

| Gap | Risk | Proposed mitigation |
| --- | --- | --- |
| `WS /agent/chat` is not under the 8-per-minute cap | A long live session can still call the model many times | Use the same `QueryLimiter` on each new chat turn |
| `POST /knowledge/query` has the same gap | The training assistant can be called in a loop | Add the same cap on that route |
| No automated page to the SIC or the Florida Attorney General | A person could miss the notice window | Add a checklist on the incident record when the data is personal |
| The supplier-order pipeline does not exist yet | A future build could approve a large order on its own | Keep `supplier_order` behind `requires_human_confirmation` before any order is sent |
