#!/usr/bin/env bash
# exit 0 = markers visible after 2D toggle (good); 1 = missing (bad); 125 = cannot test
WT="C:/Users/Admin/AppData/Local/Temp/claude/s/986226982364/scratchpad/wt-700"
powershell -NoProfile -Command "Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { \$_.LocalPort -in 8000,5173 } | ForEach-Object { Stop-Process -Id \$_.OwningProcess -Force -ErrorAction SilentlyContinue }" >/dev/null 2>&1
sleep 3
cd "$WT" && git rev-parse --short HEAD
cd "$WT/web" && [ -d node_modules ] || exit 125
PYTHONPATH="$WT/src" SMARTHOME_ENVIRONMENT=local SMARTHOME_DEV_IDENTITY_ENABLED=true SMARTHOME_LIVING_HOME_ENABLED=true SMARTHOME_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173 nohup python -m uvicorn smarthome.api.main:app --host 127.0.0.1 --port 8000 > "C:/Users/Admin/AppData/Local/Temp/claude/s/986226982364/scratchpad/bis-api.log" 2>&1 &
nohup node node_modules/vite/bin/vite.js --port 5173 --strictPort --host 127.0.0.1 > "C:/Users/Admin/AppData/Local/Temp/claude/s/986226982364/scratchpad/bis-vite.log" 2>&1 &
for i in $(seq 1 30); do curl -s -o /dev/null http://127.0.0.1:5173/ && curl -s http://127.0.0.1:8000/health >/dev/null && break; sleep 2; done
out=$(NODE_PATH="$PWD/node_modules" timeout 150 node "C:/Users/Admin/AppData/Local/Temp/claude/s/986226982364/scratchpad/probe_markers.mjs" 2>&1 | grep "after 2D")
echo "$out"
echo "$out" | grep -q "marker ceiling 1" && exit 0 || exit 1
