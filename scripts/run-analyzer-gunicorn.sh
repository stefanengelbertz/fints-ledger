#!/bin/sh
set -eu

# Convenience launcher for Alpine/Linux production deployments.
# Override with env vars if your paths/ports differ. By default, BASE_DIR is
# the repo root (parent of this scripts/ directory), so the launcher works
# regardless of where the user has cloned the project.
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
BASE_DIR="${BASE_DIR:-$(dirname "$SCRIPT_DIR")}"
VENV_BIN="${VENV_BIN:-$BASE_DIR/venv/bin}"
GUNICORN_BIN="${GUNICORN_BIN:-$VENV_BIN/gunicorn}"
CONFIG_PATH="${BANKING_CONFIG:-$BASE_DIR/config.yaml}"
WORKERS="${ANALYZER_WORKERS:-2}"
BIND_ADDR="${ANALYZER_BIND:-127.0.0.1:8050}"
TIMEOUT="${ANALYZER_TIMEOUT:-120}"

if [ ! -x "$GUNICORN_BIN" ]; then
  echo "ERROR: gunicorn not found or not executable: $GUNICORN_BIN" >&2
  echo "Install it inside the venv:" >&2
  echo "  $VENV_BIN/pip install -e \"$BASE_DIR\"[gunicorn]" >&2
  exit 127
fi

if [ ! -f "$CONFIG_PATH" ]; then
  echo "WARN: BANKING_CONFIG file not found: $CONFIG_PATH" >&2
  echo "      Built-in analyzer defaults will be used." >&2
fi

cd "$BASE_DIR"

# Use the callable-with-parens syntax (module:factory()) instead of the
# dedicated --factory flag. Gunicorn evaluates the expression via eval() in
# util.import_app, which has worked since 19.x and so is compatible with
# older distribution packages (e.g. Alpine's py3-gunicorn) that predate the
# --factory flag introduced in Gunicorn 20.1.
exec env BANKING_CONFIG="$CONFIG_PATH" \
  "$GUNICORN_BIN" \
  --workers "$WORKERS" \
  --bind "$BIND_ADDR" \
  --timeout "$TIMEOUT" \
  --access-logfile - \
  --error-logfile - \
  "fints_ledger.analyzer.wsgi:create_wsgi_server()"
