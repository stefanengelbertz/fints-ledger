#!/bin/sh
set -eu

# Install systemd unit for FinTS Ledger (Debian 12+). Run as root.

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
BASE_DIR="${BASE_DIR:-$(dirname "$SCRIPT_DIR")}"
SERVICE_NAME="${SERVICE_NAME:-fints-ledger}"
RUNNER="${RUNNER:-$BASE_DIR/scripts/run-fints-ledger.sh}"
UNIT_PATH="/etc/systemd/system/${SERVICE_NAME}.service"
RUN_AS="${RUN_AS:-root}"

if [ "$(id -u)" -ne 0 ]; then
  echo "ERROR: Run as root." >&2
  exit 1
fi

if [ ! -x "$RUNNER" ]; then
  echo "ERROR: Launcher not executable: $RUNNER" >&2
  exit 1
fi

cat >"$UNIT_PATH" <<EOF
[Unit]
Description=FinTS Ledger (Dash + scheduler)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$RUN_AS
WorkingDirectory=$BASE_DIR
Environment=FINTS_LEDGER_HOME=$BASE_DIR
ExecStart=$RUNNER
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

chmod 644 "$UNIT_PATH"
systemctl daemon-reload
systemctl enable "$SERVICE_NAME.service"
systemctl restart "$SERVICE_NAME.service" || true
echo "Installed $UNIT_PATH and started $SERVICE_NAME."
echo "Follow logs: journalctl -u ${SERVICE_NAME}.service -f"
