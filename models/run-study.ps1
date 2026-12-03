# C0-C3 + PPO, tek seed, tam dönem. Yarıda kalırsa yeniden çalıştırın: kaldığı yerden sürer.
$StudyId = "75b4ec85-f39a-4747-86a0-6ab139e078e5"
$root = "C:\Users\Renicames\Desktop\Okul\Mindex"
$Log = "$root\models\logs\study-ppo.log"
$env:MINDEX_REGIME_MODEL_PATH = "$root\models\regime-hmm-trend-30.json"
$env:MINDEX_PPO_MODEL_DIR = "$root\models\ppo\seed-1"
$env:MINDEX_LLM_TIMEOUT_SECONDS = "180"
$env:PYTHONIOENCODING = "utf-8"; $env:PYTHONUTF8 = "1"
Add-Type -Namespace Win32 -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint esFlags);'
[Win32.Power]::SetThreadExecutionState([uint32]"0x80000001") | Out-Null
Set-Location "$root\backend"
"=== start $(Get-Date -Format o)" | Out-File -Append -Encoding utf8 $Log
python -m uv run python ..\models\run_parallel.py $StudyId 8080,8090,8091,8092,8093 2>&1 | ForEach-Object { "$_" | Out-File -Append -Encoding utf8 $Log; $_ }
"=== exit $LASTEXITCODE at $(Get-Date -Format o)" | Out-File -Append -Encoding utf8 $Log
Read-Host "Bitti. Kapatmak icin Enter"
