#!/bin/sh
# Stop the server started by run_server.sh (kills by recorded PID + anything on :8080).
cd "$(dirname "$0")"
[ -f server.pid ] && kill "$(cat server.pid)" 2>/dev/null && echo "killed PID $(cat server.pid)"
# also free the port if a reloaded child is still bound
P=$(ss -ltnp 2>/dev/null | grep ':8080' | grep -oE 'pid=[0-9]+' | grep -oE '[0-9]+' | sort -u)
for x in $P; do kill "$x" 2>/dev/null; done
rm -f server.pid
echo "stopped"
