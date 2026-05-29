#!/bin/sh
set -eu
# Disable and remove systemd unit for FinTS Ledger.
SERVICE_NAME="${SERVICE_NAME:-fints-ledger}"
UNIT_PATH="/etc/systemd/system/${SERVICE_NAME}.service"

if [ "$(id -u)" -ne 0 ]; then
  echo "ERROR: Run as root." >&2
  exit 1
fi

systemctl stop "${SERVICE_NAME}.service" 2>/dev/null || true
systemctl disable "${SERVICE_NAME}.service" 2>/dev/null || true
rm -f "$UNIT_PATH"
systemctl daemon-reload
echo "Removed $UNIT_PATH"
