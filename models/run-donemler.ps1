# Dönem sağlamlığı: C0-C3, üç eğitim çeyreği, tek seed, PPO'suz. Çalışmalar sırayla, her biri 5 koşul paralel.
$Studies = "add53be4-7ff5-46c7-9a6d-cf8a55d40130", "fde03d59-2b6d-4f1e-89f6-92fa3da5329b", "3a0e7d2e-ad39-47bf-b4ff-26c207792f45"
$root = "C:\Users\Renicames\Desktop\Okul\Mindex"
$Log = "$root\models\logs\study-donemler.log"
$env:MINDEX_REGIME_MODEL_PATH = "$root\models\regime-hmm-trend-30.json"
$env:MINDEX_LLM_TIMEOUT_SECONDS = "180"
$env:PYTHONIOENCODING = "utf-8"; $env:PYTHONUTF8 = "1"
Add-Type -Namespace Win32 -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint esFlags);'
[Win32.Power]::SetThreadExecutionState([uint32]"0x80000001") | Out-Null
Set-Location "$root\backend"
foreach ($s in $Studies) {
  "=== start $s $(Get-Date -Format o)" | Out-File -Append -Encoding utf8 $Log
  python -m uv run python ..\models\run_parallel.py $s 8080,8090,8091,8092,8093 2>&1 | ForEach-Object { "$_" | Out-File -Append -Encoding utf8 $Log }
  "=== exit $LASTEXITCODE $s $(Get-Date -Format o)" | Out-File -Append -Encoding utf8 $Log
}
"=== hepsi bitti $(Get-Date -Format o)" | Out-File -Append -Encoding utf8 $Log
