#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOST="127.0.0.1"
PORT="5173"
URL="http://${HOST}:${PORT}"
PID_FILE="/tmp/hockeyjockey-dev.pid"
LOG_FILE="/tmp/hockeyjockey-dev.log"

print_help() {
  cat <<EOF
Användning: $(basename "$0") [kommando]

Hanterar HockeyJockeys lokala Vite dev-server (${URL}).

Kommandon:
  start       Startar dev-servern i bakgrunden (standard om inget anges)
  stop        Stoppar aktiv dev-server och rensar PID-filen
  restart     Stoppar och startar om dev-servern
  status      Visar körstatus, PID, URL och HTTP-svar
  -h, --help  Visar denna hjälptext
EOF
}

is_pid_running() {
  local pid="$1"
  [[ -n "${pid}" ]] && kill -0 "${pid}" 2>/dev/null
}

read_pid_file() {
  if [[ -f "${PID_FILE}" ]]; then
    tr -d '[:space:]' < "${PID_FILE}"
  fi
}

http_code() {
  local target_url="$1"
  local code
  code="$(curl -s -o /dev/null -w "%{http_code}" --max-time 2 "${target_url}" 2>/dev/null || true)"
  echo "${code:-000}"
}

is_port_listening() {
  if command -v ss >/dev/null 2>&1; then
    ss -tln "sport = :${PORT}" | grep -q ":${PORT}"
  else
    [[ "$(http_code "${URL}/")" != "000" ]]
  fi
}

find_port_pids() {
  if command -v ss >/dev/null 2>&1; then
    ss -tlnp "sport = :${PORT}" 2>/dev/null \
      | grep -oE 'pid=[0-9]+' \
      | cut -d= -f2 \
      | sort -u || true
  fi
}

kill_process_tree() {
  local pid="$1"
  if ! is_pid_running "${pid}"; then
    return 0
  fi

  # Försök avsluta processgruppen först (eftersom servern startas med setsid)
  kill -TERM -- "-${pid}" 2>/dev/null || kill -TERM "${pid}" 2>/dev/null || true

  local i
  for i in $(seq 1 15); do
    if ! is_pid_running "${pid}"; then
      return 0
    fi
    sleep 0.2
  done

  kill -KILL -- "-${pid}" 2>/dev/null || kill -KILL "${pid}" 2>/dev/null || true
}

cmd_start() {
  local existing_pid
  existing_pid="$(read_pid_file)"

  if [[ -n "${existing_pid}" ]] && is_pid_running "${existing_pid}"; then
    if [[ "$(http_code "${URL}/")" == "200" ]]; then
      echo "HockeyJockey dev-server kör redan (PID: ${existing_pid})."
      echo "URL: ${URL}"
      return 0
    fi
  fi

  if is_port_listening && [[ "$(http_code "${URL}/")" == "200" ]]; then
    echo "HockeyJockey dev-server svarar redan på ${URL} (extern process)."
    echo "URL: ${URL}"
    return 0
  fi

  # Rensa eventuell gammal PID-fil
  rm -f "${PID_FILE}"

  echo "Startar HockeyJockey dev-server på ${URL}..."
  (
    cd "${SCRIPT_DIR}"
    setsid npm run dev -- --host "${HOST}" --port "${PORT}" </dev/null >"${LOG_FILE}" 2>&1 &
    echo $! > "${PID_FILE}"
  )

  local new_pid
  new_pid="$(read_pid_file)"

  local attempt code
  for attempt in $(seq 1 20); do
    if ! is_pid_running "${new_pid}"; then
      echo "FEL: Dev-servern avslutades oväntat under uppstart." >&2
      rm -f "${PID_FILE}"
      if [[ -f "${LOG_FILE}" ]]; then
        echo "--- Sista raderna ur ${LOG_FILE} ---" >&2
        tail -n 30 "${LOG_FILE}" >&2 || true
      fi
      return 1
    fi

    code="$(http_code "${URL}/")"
    if [[ "${code}" == "200" ]]; then
      echo "HockeyJockey dev-server startad (PID: ${new_pid})."
      echo "URL: ${URL}"
      echo "Logg: ${LOG_FILE}"
      return 0
    fi
    sleep 0.5
  done

  echo "FEL: Dev-servern svarade inte med HTTP 200 inom 10 sekunder." >&2
  if [[ -f "${LOG_FILE}" ]]; then
    echo "--- Sista raderna ur ${LOG_FILE} ---" >&2
    tail -n 30 "${LOG_FILE}" >&2 || true
  fi
  return 1
}

cmd_stop() {
  local stopped=0
  local pid
  pid="$(read_pid_file)"

  if [[ -n "${pid}" ]]; then
    if is_pid_running "${pid}"; then
      echo "Stoppar HockeyJockey dev-server (PID: ${pid})..."
      kill_process_tree "${pid}"
      stopped=1
    fi
    rm -f "${PID_FILE}"
  fi

  # Säkerställ att ingen kvarvarande process lyssnar på porten
  local port_pids p
  port_pids="$(find_port_pids)"
  if [[ -n "${port_pids}" ]]; then
    for p in ${port_pids}; do
      if is_pid_running "${p}"; then
        echo "Stoppar process på port ${PORT} (PID: ${p})..."
        kill -TERM "${p}" 2>/dev/null || true
        sleep 0.3
        if is_pid_running "${p}"; then
          kill -KILL "${p}" 2>/dev/null || true
        fi
        stopped=1
      fi
    done
  fi

  if [[ "${stopped}" -eq 1 ]]; then
    echo "HockeyJockey dev-server stoppad."
  else
    echo "HockeyJockey dev-server körde inte."
  fi
  return 0
}

cmd_status() {
  local pid root_code tts_code running_label
  pid="$(read_pid_file)"
  root_code="$(http_code "${URL}/")"
  tts_code="$(http_code "${URL}/api/tts/status")"

  if [[ -n "${pid}" ]] && is_pid_running "${pid}"; then
    running_label="KÖR (PID: ${pid})"
  elif is_port_listening; then
    local port_pids
    port_pids="$(find_port_pids | tr '\n' ' ' | sed 's/ $//')"
    running_label="KÖR (port ${PORT}, PID: ${port_pids:-okänd})"
  else
    running_label="STOPPAD"
  fi

  echo "Status: ${running_label}"
  echo "URL:    ${URL}"
  echo "HTTP /:               ${root_code}"
  echo "HTTP /api/tts/status: ${tts_code}"
  return 0
}

main() {
  local cmd="${1:-start}"
  case "${cmd}" in
    start)
      cmd_start
      ;;
    stop)
      cmd_stop
      ;;
    restart)
      cmd_stop
      cmd_start
      ;;
    status)
      cmd_status
      ;;
    -h|--help)
      print_help
      ;;
    *)
      echo "Okänt kommando: ${cmd}" >&2
      echo "" >&2
      print_help >&2
      return 1
      ;;
  esac
}

main "$@"
