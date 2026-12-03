#!/bin/sh
# Çok kesintili öldür/sürdür testi. Kullanım: repro72-kills.sh <etiket> <study_id> <port> <on|off>
# Koşuyu önbellek dalının çalışma ağacından koşturur; 4 farklı günde, günün farklı anlarında zorla öldürür.
label=$1; SID=$2; port=$3; cache=$4
cd /c/Users/Renicames/Desktop/Okul/Mindex/.claude/worktrees/agent-ae97535b0a59e328d/backend || exit 1
export MINDEX_REGIME_MODEL_PATH='C:\Users\Renicames\Desktop\Okul\Mindex\models\regime-hmm-trend-30.json'
export MINDEX_PPO_MODEL_DIR='C:\Users\Renicames\Desktop\Okul\Mindex\models\ppo\seed-1'
export MINDEX_SNAPSHOT_DIR='C:\Users\Renicames\Desktop\Okul\Mindex\data\snapshots'
export MINDEX_LLM_TIMEOUT_SECONDS=180 PYTHONUTF8=1 PYTHONIOENCODING=utf-8
[ "$cache" = off ] && export MINDEX_LLM_RESPONSE_CACHE=false
M=/c/Users/Renicames/Desktop/Okul/Mindex/models
log=$M/logs/repro72-$label.log
day() { docker exec mindex-db-1 psql -U mindex -d mindex -Atc "select coalesce(last_checkpoint_day::text,'') from experiments where study_id='$SID' and condition='C1'"; }
status() { docker exec mindex-db-1 psql -U mindex -d mindex -Atc "select status from experiments where study_id='$SID' and condition='C1'"; }
start() { python -m uv run python $M/repro72.py "$SID" "$port" >> "$log" 2>&1 & }
start
set -- "2025-10-08 6" "2025-10-15 18" "2025-10-22 30" "2025-10-29 42"
for kd in "$@"; do
  d=${kd% *}; off=${kd#* }
  until [ "$(day)" \> "$d" ] || [ "$(day)" = "$d" ]; do sleep 5; done
  sleep "$off"
  echo "$label: oldurme, checkpoint $(day), gecikme $off sn"
  powershell.exe -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { \$_.CommandLine -like '*repro72.py*$SID*' } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force }"
  sleep 15
  start
done
until [ "$(status)" = completed ] || [ "$(status)" = failed ]; do sleep 15; done
echo "$label: bitti, durum $(status), checkpoint $(day)"
