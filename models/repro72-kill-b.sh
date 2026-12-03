#!/bin/sh
# b koşusu 2025-11-14'ü geçince sürecini zorla öldürür (A çalışmasındaki gibi), sonra sürdürür.
SID=6c65bdae-d9fd-45ea-8952-3a6de85e07f0
day() { docker exec mindex-db-1 psql -U mindex -d mindex -Atc "select coalesce(last_checkpoint_day::text,'') from experiments where study_id='$SID' and condition='C1'"; }
until [ "$(day)" \> "2025-11-14" ]; do sleep 20; done
sleep 7  # günün ortasına denk gelsin
echo "oldurme oncesi checkpoint: $(day)"
powershell.exe -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { \$_.CommandLine -like '*repro72.py*$SID*' } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force; 'olduruldu pid ' + \$_.ProcessId }"
sleep 20
echo "olum sonrasi checkpoint: $(day); surduruluyor"
sh /c/Users/Renicames/Desktop/Okul/Mindex/models/repro72.sh b $SID 8091
echo "b bitti (exit $?)"
