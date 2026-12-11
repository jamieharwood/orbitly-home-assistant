#!/bin/bash
# Start Orbitly, the Ingress proxy, and the MQTT Discovery bridge.
# If any of them exits, stop the others so Home Assistant restarts the App.

set -euo pipefail

export PYTHONPATH=/opt/orbitly
export PYTHONUNBUFFERED=1

cd /opt/orbitly
mkdir -p /tmp/nginx-body /tmp/nginx-proxy /tmp/nginx-fastcgi /tmp/nginx-uwsgi /tmp/nginx-scgi

python3 -m bridge.configure

set -a
# shellcheck disable=SC1091
source /tmp/orbitly-java.env
set +a

java_pid=""
nginx_pid=""
bridge_pid=""

shutdown() {
    local signal="${1:-TERM}"
    if [[ -n "${bridge_pid}" ]]; then
        kill "-${signal}" "${bridge_pid}" 2>/dev/null || true
    fi
    if [[ -n "${nginx_pid}" ]]; then
        kill "-${signal}" "${nginx_pid}" 2>/dev/null || true
    fi
    if [[ -n "${java_pid}" ]]; then
        kill "-${signal}" "${java_pid}" 2>/dev/null || true
    fi
}

trap 'shutdown TERM; wait; exit 0' TERM INT

java \
    --enable-native-access=ALL-UNNAMED \
    --add-opens java.base/java.lang=ALL-UNNAMED \
    --add-opens java.base/java.util=ALL-UNNAMED \
    -XX:+EnableDynamicAgentLoading \
    -XX:MaxRAMPercentage=50 \
    -XX:+ExitOnOutOfMemoryError \
    -jar /opt/orbitly/orbitly.jar &
java_pid=$!

nginx -c /tmp/orbitly-nginx.conf -g "daemon off;" &
nginx_pid=$!

python3 -m bridge &
bridge_pid=$!

# Poll instead of `wait -n pid` so this works on the Bash shipped with Ubuntu 22.04.
status=0
while true; do
    if ! kill -0 "${java_pid}" 2>/dev/null; then
        wait "${java_pid}" || status=$?
        break
    fi
    if ! kill -0 "${nginx_pid}" 2>/dev/null; then
        wait "${nginx_pid}" || status=$?
        break
    fi
    if ! kill -0 "${bridge_pid}" 2>/dev/null; then
        wait "${bridge_pid}" || status=$?
        break
    fi
    sleep 1
done

shutdown TERM
wait || true
exit "${status}"
