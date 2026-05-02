#!/bin/sh
set -eu

# Unified helper for Alpine/OpenRC analyzer service operations.
# Commands:
#   install | uninstall | start | stop | restart | status | logs | tail

SERVICE_NAME="${SERVICE_NAME:-fints-analyzer}"
LOG_DIR="${LOG_DIR:-/var/log}"
OUTPUT_LOG="$LOG_DIR/$SERVICE_NAME.out"
ERROR_LOG="$LOG_DIR/$SERVICE_NAME.err"
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
INSTALL_SCRIPT="$SCRIPT_DIR/install-analyzer-service-alpine.sh"
UNINSTALL_SCRIPT="$SCRIPT_DIR/uninstall-analyzer-service-alpine.sh"

usage() {
  cat <<'EOF'
Usage: ./scripts/manage-analyzer-service-alpine.sh <command>

Commands:
  install     Install OpenRC service via install-analyzer-service-alpine.sh
  uninstall   Remove OpenRC service via uninstall-analyzer-service-alpine.sh
  start       Start service with rc-service
  stop        Stop service with rc-service
  restart     Restart service with rc-service
  status      Show service status with rc-service
  logs        Print the last 200 lines of stdout and stderr log files
  tail        Follow both log files live (tail -F); Ctrl+C to stop

Environment overrides are forwarded to install/uninstall scripts:
  BASE_DIR, BANKING_CONFIG, ANALYZER_WORKERS, ANALYZER_BIND, ANALYZER_TIMEOUT
  SERVICE_NAME, LOG_DIR, INITD_PATH,
  ENABLE_SERVICE, START_SERVICE, STOP_SERVICE, DISABLE_SERVICE
EOF
}

# OpenRC writes the log files as root:root with mode 0640, so a regular user
# cannot read them directly. If we detect that, we transparently re-run the
# individual tail commands via sudo. The user only needs to authenticate
# once per sudo credential cache window.
logs_need_sudo() {
  if [ "$(id -u)" -eq 0 ]; then
    return 1
  fi
  for f in "$OUTPUT_LOG" "$ERROR_LOG"; do
    if [ -e "$f" ] && [ ! -r "$f" ]; then
      return 0
    fi
  done
  return 1
}

show_logs() {
  printed=0
  SUDO=""
  if logs_need_sudo; then
    if ! command -v sudo >/dev/null 2>&1; then
      echo "ERROR: log files are not readable by user '$(id -un)' and sudo is not installed." >&2
      echo "Install sudo (apk add sudo) or run this command as root." >&2
      exit 1
    fi
    SUDO="sudo"
  fi
  for f in "$OUTPUT_LOG" "$ERROR_LOG"; do
    if [ -e "$f" ]; then
      echo "===== $f (last 200 lines) ====="
      $SUDO tail -n 200 "$f" || true
      echo
      printed=$((printed + 1))
    fi
  done
  if [ "$printed" -eq 0 ]; then
    echo "No service log files found at:" >&2
    echo "  $OUTPUT_LOG" >&2
    echo "  $ERROR_LOG" >&2
    echo "Has the service been installed?" >&2
    exit 1
  fi
}

tail_logs() {
  targets=""
  for f in "$OUTPUT_LOG" "$ERROR_LOG"; do
    if [ -e "$f" ]; then
      targets="$targets $f"
    fi
  done
  if [ -z "$targets" ]; then
    echo "No service log files found. Install the service first." >&2
    exit 1
  fi
  SUDO=""
  if logs_need_sudo; then
    if ! command -v sudo >/dev/null 2>&1; then
      echo "ERROR: log files are not readable by user '$(id -un)' and sudo is not installed." >&2
      echo "Install sudo (apk add sudo) or run this command as root." >&2
      exit 1
    fi
    SUDO="sudo"
  fi
  # shellcheck disable=SC2086
  exec $SUDO tail -n 50 -F $targets
}

if [ "${1:-}" = "" ]; then
  usage
  exit 2
fi

cmd="$1"

require_root() {
  if [ "$(id -u)" -ne 0 ]; then
    echo "ERROR: '$cmd' requires root privileges." >&2
    exit 1
  fi
}

case "$cmd" in
  install)
    require_root
    exec "$INSTALL_SCRIPT"
    ;;
  uninstall)
    require_root
    exec "$UNINSTALL_SCRIPT"
    ;;
  start|stop|restart)
    require_root
    exec rc-service "$SERVICE_NAME" "$cmd"
    ;;
  status)
    exec rc-service "$SERVICE_NAME" status
    ;;
  logs)
    show_logs
    ;;
  tail)
    tail_logs
    ;;
  -h|--help|help)
    usage
    ;;
  *)
    echo "ERROR: Unknown command: $cmd" >&2
    usage
    exit 2
    ;;
esac
