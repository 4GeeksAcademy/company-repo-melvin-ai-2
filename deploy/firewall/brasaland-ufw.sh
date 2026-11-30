#!/bin/sh
# Public host firewall for Brasaland.
# HTTPS carries the API, both dashboards, SSE, and the support WebSocket.
# SSH is for the brasaland user only. Data stores and admin ports stay closed.

set -eu

ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp comment "SSH for the brasaland ops user"
ufw allow 443/tcp comment "HTTPS API, dashboards, SSE, and WebSocket"
ufw deny 6379/tcp comment "Redis is not public"
ufw deny 6333/tcp comment "Qdrant is not public"
ufw deny 5555/tcp comment "Flower is not public"
ufw deny 8765/tcp comment "MCP is not public"
ufw deny 5432/tcp comment "Inventory database is not public"
ufw deny 8000/tcp comment "API is reached through HTTPS"
ufw deny 3000/tcp comment "Website is reached through HTTPS"
ufw deny 3001/tcp comment "Backoffice is reached through HTTPS"

echo "Brasaland firewall: allow 22 and 443, deny every other listed port"
