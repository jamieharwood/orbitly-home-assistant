#!/bin/bash
# Start the local history database when needed, then Orbitly, the Ingress
# proxy, and the MQTT Discovery bridge. Historic backfill runs beside them
# and must not keep the dashboard from starting. If Orbitly, nginx, or the
# bridge exits, stop the others so Home Assistant restarts the App.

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
mongo_pid=""
backfill_pid=""

shutdown() {
    local signal="${1:-TERM}"
    if [[ -n "${backfill_pid}" ]]; then
        kill "-${signal}" "${backfill_pid}" 2>/dev/null || true
    fi
    if [[ -n "${bridge_pid}" ]]; then
        kill "-${signal}" "${bridge_pid}" 2>/dev/null || true
    fi
    if [[ -n "${nginx_pid}" ]]; then
        kill "-${signal}" "${nginx_pid}" 2>/dev/null || true
    fi
    if [[ -n "${java_pid}" ]]; then
        kill "-${signal}" "${java_pid}" 2>/dev/null || true
    fi
    if [[ -n "${mongo_pid}" ]]; then
        kill "-${signal}" "${mongo_pid}" 2>/dev/null || true
    fi
}

trap 'shutdown TERM; wait; exit 0' TERM INT

if [[ "${SPRING_DATA_MONGODB_URI:-}" == "mongodb://127.0.0.1:27017/orbitly" ]]; then
    mkdir -p /data/mongodb
    if command -v mongod >/dev/null 2>&1; then
        echo "orbitly: starting local history database in /data/mongodb"
        mongod \
            --dbpath /data/mongodb \
            --bind_ip 127.0.0.1 \
            --port 27017 \
            --wiredTigerCacheSizeGB 0.25 \
            --nounixsocket &
        mongo_pid=$!
        mongo_ready=0
        for _ in $(seq 1 30); do
            if (echo > /dev/tcp/127.0.0.1/27017) >/dev/null 2>&1; then
                mongo_ready=1
                break
            fi
            if ! kill -0 "${mongo_pid}" 2>/dev/null; then
                break
            fi
            sleep 1
        done
        if [[ "${mongo_ready}" -eq 1 ]]; then
            echo "orbitly: local history database is ready"
        else
            echo "orbitly: local history database is not ready yet; the dashboard will still start"
        fi
    else
        echo "orbitly: local history database was not started (mongod is missing)"
    fi
fi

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

python3 -m bridge.historic &
backfill_pid=$!

# Poll instead of `wait -n pid` so this works on the Bash shipped with Ubuntu 22.04.
# The historic backfill and the local database are not in this loop: a long
# backfill, or a database that exits, must not take down the dashboard.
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
