#!/bin/sh
# #72: sürdürülen koşunun istek gövdeleri kesintisiz koşununkilerle aynı mı? (C0, 9 gün)
# X kesintisiz; Y 3. günün ikinci çağrısı sürerken öldürülür ve sürdürülür. Gövdeler sırayla karşılaştırılır.
cd /c/Users/Renicames/Desktop/Okul/Mindex/backend || exit 1
export MINDEX_REGIME_MODEL_PATH='C:\Users\Renicames\Desktop\Okul\Mindex\models\regime-hmm-trend-30.json'
export MINDEX_PPO_MODEL_DIR='C:\Users\Renicames\Desktop\Okul\Mindex\models\ppo\seed-1'
export MINDEX_LLM_TIMEOUT_SECONDS=180 PYTHONUTF8=1 PYTHONIOENCODING=utf-8 REPRO_COND=C1
L=../models/logs
OWNER=$(docker exec mindex-db-1 psql -U mindex -d mindex -Atc "select u.email from users u join studies s on s.owner_id=u.id where s.id='75b4ec85-f39a-4747-86a0-6ab139e078e5'")
mk() { python -m uv run mindex study create --owner "$OWNER" --name "repro72 $1" --start 2025-10-01 --end 2025-10-12 --agents llm-momentum llm-mean-reversion llm-sentiment llm-risk-averse buy-hold-btc equal-weight ppo --seeds 1 2>&1 | grep -o "[0-9a-f]\{8\}-[0-9a-f-]\{27\}" | head -1; }
X=$(mk govde-c1-x); Y=$(mk govde-c1-y)
echo "X=$X Y=$Y"
rm -f $L/cx.jsonl $L/cy1.jsonl $L/cy2.jsonl
REPRO_CAPTURE=$L/cx.jsonl python -m uv run python ../models/repro72.py "$X" 8080 capture > $L/repro72-bx.log 2>&1 &
PX=$!
REPRO_CAPTURE=$L/cy1.jsonl python -m uv run python ../models/repro72.py "$Y" 8090 capture > $L/repro72-by.log 2>&1 &
until [ "$(docker exec mindex-db-1 psql -U mindex -d mindex -Atc "select coalesce(last_checkpoint_day::text,'') from experiments where study_id='$Y' and condition='C1'")" = "2025-10-08" ]; do sleep 3; done
sleep 6
powershell.exe -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { \$_.CommandLine -like '*repro72.py*$Y*' } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force }"
echo "Y olduruldu: $(wc -l < $L/cy1.jsonl) istek sonra"
sleep 10
REPRO_CAPTURE=$L/cy2.jsonl python -m uv run python ../models/repro72.py "$Y" 8090 capture >> $L/repro72-by.log 2>&1
wait $PX
echo "X: $(wc -l < $L/cx.jsonl) istek; Y: $(wc -l < $L/cy1.jsonl) + $(wc -l < $L/cy2.jsonl)"
