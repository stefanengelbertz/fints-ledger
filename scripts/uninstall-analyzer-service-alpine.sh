#!/bin/sh
set -eu

# Uninstall the OpenRC service for the analyzer on Alpine Linux.
# Run as root inside Alpine/LXC.

SERVICE_NAME="${SERVICE_NAME:-fints-analyzer}"
INITD_PATH="${INITD_PATH:-/etc/init.d/$SERVICE_NAME}"
LOG_DIR="${LOG_DIR:-/var/log}"
STOP_SERVICE="${STOP_SERVICE:-1}"       # 1 => stop service first (if present)
DISABLE_SERVICE="${DISABLE_SERVICE:-1}" # 1 => rc-update del <service> default
REMOVE_LOGS="${REMOVE_LOGS:-0}"         # 1 => also delete /var/log/<service>.*

if [ "$(id -u)" -ne 0 ]; then
  echo "ERROR: Run as root (required to modify /etc/init.d and OpenRC)." >&2
  exit 1
fi

if [ "$STOP_SERVICE" = "1" ]; then
  rc-service "$SERVICE_NAME" stop >/dev/null 2>&1 || true
fi

if [ "$DISABLE_SERVICE" = "1" ]; then
  rc-update del "$SERVICE_NAME" default >/dev/null 2>&1 || true
fi

if [ -e "$INITD_PATH" ]; then
  rm -f "$INITD_PATH"
  echo "Removed: $INITD_PATH"
else
  echo "No init script found at: $INITD_PATH"
fi

if [ "$REMOVE_LOGS" = "1" ]; then
  for f in "$LOG_DIR/$SERVICE_NAME.out" "$LOG_DIR/$SERVICE_NAME.err"; do
    if [ -e "$f" ]; then
      rm -f "$f"
      echo "Removed: $f"
    fi
  done
fi

echo "Done."
