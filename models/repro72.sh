#!/bin/sh
# Kullanım: repro72.sh <etiket> <study_id> <port> [nocache]
cd /c/Users/Renicames/Desktop/Okul/Mindex/backend || exit 1
export MINDEX_REGIME_MODEL_PATH='C:\Users\Renicames\Desktop\Okul\Mindex\models\regime-hmm-trend-30.json'
export MINDEX_PPO_MODEL_DIR='C:\Users\Renicames\Desktop\Okul\Mindex\models\ppo\seed-1'
export MINDEX_LLM_TIMEOUT_SECONDS=180 PYTHONUTF8=1 PYTHONIOENCODING=utf-8
label=$1; shift
exec python -m uv run python ../models/repro72.py "$@" >> "../models/logs/repro72-$label.log" 2>&1
