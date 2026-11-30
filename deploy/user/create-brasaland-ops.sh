#!/bin/sh
# Dedicated non-root user for Brasaland operations.
# Code, logs, and secrets are separate directories with explicit modes.

set -eu

if ! id brasaland >/dev/null 2>&1; then
  useradd --create-home --uid 1000 --shell /bin/bash brasaland
fi

install -d -o brasaland -g brasaland -m 755 /opt/brasaland/app
install -d -o brasaland -g brasaland -m 750 /opt/brasaland/logs
install -d -o brasaland -g brasaland -m 700 /opt/brasaland/secrets

echo "brasaland owns /opt/brasaland/app (755), logs (750), and secrets (700)"
