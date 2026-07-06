#!/bin/sh
# Start the API server in the background, logging to app.log, and record its PID.
cd "$(dirname "$0")"
nohup ./venv/bin/python start.py > app.log 2>&1 &
echo $! > server.pid
echo "Server started (PID $(cat server.pid)), logging to app.log"
