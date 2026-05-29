#!/bin/sh
set -eu

# Production launcher: Gunicorn with one worker (Dash + APScheduler in-process).
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
BASE_DIR="${BASE_DIR:-$(dirname "$SCRIPT_DIR")}"
VENV_BIN="${VENV_BIN:-$BASE_DIR/venv/bin}"
GUNICORN_BIN="${GUNICORN_BIN:-$VENV_BIN/gunicorn}"
BIND_ADDR="${FINTS_LEDGER_BIND:-${ANALYZER_BIND:-127.0.0.1:8050}}"
TIMEOUT="${FINTS_LEDGER_TIMEOUT:-${ANALYZER_TIMEOUT:-120}}"

export FINTS_LEDGER_HOME="${FINTS_LEDGER_HOME:-$BASE_DIR}"

if [ ! -x "$GUNICORN_BIN" ]; then
  echo "ERROR: gunicorn not found or not executable: $GUNICORN_BIN" >&2
  echo "Install: pip install -e \"$BASE_DIR\"[gunicorn,analyzer]" >&2
  exit 127
fi

cd "$BASE_DIR"

exec "$GUNICORN_BIN" \
  --workers 1 \
  --bind "$BIND_ADDR" \
  --timeout "$TIMEOUT" \
  --access-logfile - \
  --error-logfile - \
  "fints_ledger.analyzer.wsgi:create_wsgi_server()"
