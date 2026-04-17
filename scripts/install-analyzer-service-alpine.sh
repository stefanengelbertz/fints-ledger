#!/bin/sh
set -eu

# Install an OpenRC service for the analyzer Gunicorn launcher on Alpine Linux.
# Run as root inside Alpine/LXC.

# BASE_DIR defaults to the repo root (parent of this scripts/ directory),
# so `sudo ./scripts/install-analyzer-service-alpine.sh` works from any
# clone location without requiring an env override.
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
BASE_DIR="${BASE_DIR:-$(dirname "$SCRIPT_DIR")}"
SERVICE_NAME="${SERVICE_NAME:-fints-analyzer}"
INITD_PATH="${INITD_PATH:-/etc/init.d/$SERVICE_NAME}"
CONFIG_PATH="${BANKING_CONFIG:-$BASE_DIR/config.yaml}"
WORKERS="${ANALYZER_WORKERS:-2}"
BIND_ADDR="${ANALYZER_BIND:-127.0.0.1:8050}"
TIMEOUT="${ANALYZER_TIMEOUT:-120}"

# Log directory for service stdout/stderr. start-stop-daemon closes the
# terminal when backgrounding, so without explicit output_log / error_log
# any Gunicorn startup failure becomes invisible and OpenRC appears to hang.
LOG_DIR="${LOG_DIR:-/var/log}"
OUTPUT_LOG="$LOG_DIR/$SERVICE_NAME.out"
ERROR_LOG="$LOG_DIR/$SERVICE_NAME.err"

# Optional post-install behavior.
ENABLE_SERVICE="${ENABLE_SERVICE:-1}" # 1 => rc-update add <service> default
START_SERVICE="${START_SERVICE:-1}"   # 1 => rc-service <service> start

if [ "$(id -u)" -ne 0 ]; then
  echo "ERROR: Run as root (required to write /etc/init.d)." >&2
  exit 1
fi

if [ ! -f "$BASE_DIR/scripts/run-analyzer-gunicorn.sh" ]; then
  echo "ERROR: Missing launcher script: $BASE_DIR/scripts/run-analyzer-gunicorn.sh" >&2
  exit 1
fi

mkdir -p "$LOG_DIR"
: >"$OUTPUT_LOG"
: >"$ERROR_LOG"
chmod 640 "$OUTPUT_LOG" "$ERROR_LOG"

cat >"$INITD_PATH" <<EOF
#!/sbin/openrc-run
name="$SERVICE_NAME"
description="FinTS Ledger Transaction Analyser (Gunicorn)"
command="$BASE_DIR/scripts/run-analyzer-gunicorn.sh"
directory="$BASE_DIR"
command_background="yes"
pidfile="/run/\${RC_SVCNAME}.pid"
output_log="$OUTPUT_LOG"
error_log="$ERROR_LOG"
export BANKING_CONFIG="$CONFIG_PATH"
export ANALYZER_WORKERS="$WORKERS"
export ANALYZER_BIND="$BIND_ADDR"
export ANALYZER_TIMEOUT="$TIMEOUT"
EOF

chmod +x "$INITD_PATH"

echo "Installed OpenRC service at: $INITD_PATH"
echo "Service logs: $OUTPUT_LOG / $ERROR_LOG"

if [ "$ENABLE_SERVICE" = "1" ]; then
  rc-update add "$SERVICE_NAME" default
fi

if [ "$START_SERVICE" = "1" ]; then
  rc-service "$SERVICE_NAME" restart
fi

echo "Done."
