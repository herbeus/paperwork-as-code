#!/bin/bash
# Meldet sich am lokalen Vaultwarden an und stellt die Bitwarden-API bereit.
set -euo pipefail
[ -n "${BW_USER:-}" ] && [ -n "${BW_PASSWORD:-}" ] || { echo "VAULT_USER/VAULT_PASSWORD fehlen in .env"; sleep 60; exit 1; }
bw logout >/dev/null 2>&1 || true
bw config server https://localhost:80 >/dev/null
BW_SESSION=$(bw login "$BW_USER" --passwordenv BW_PASSWORD --raw)
export BW_SESSION
exec bw serve --hostname all --port 8087
