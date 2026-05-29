#!/bin/sh
set -eu
# systemctl wrapper for the FinTS Ledger unit (Debian/systemd).
SERVICE_NAME="${SERVICE_NAME:-fints-ledger}"
cmd="${1:-}"
if [ -z "$cmd" ]; then
  echo "usage: $0 {start|stop|restart|status}" >&2
  echo "Logs: journalctl -u ${SERVICE_NAME}.service -f" >&2
  exit 2
fi
exec systemctl "$cmd" "${SERVICE_NAME}.service"
