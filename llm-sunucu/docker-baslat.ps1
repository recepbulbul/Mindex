# Docker Desktop'i acar; ani kapanmadan kalan bozuk soket klasorlerini kenara alir.
docker info *> $null
if ($LASTEXITCODE -ne 0) {
  $ts = Get-Date -Format "MMddHHmmss"
  foreach ($d in "$env:LOCALAPPDATA\Docker\run", "$env:LOCALAPPDATA\docker-secrets-engine") {
    if (Test-Path $d) { Rename-Item $d "$d.stale-$ts" -ErrorAction SilentlyContinue; New-Item -ItemType Directory $d -Force | Out-Null }
  }
  Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe"
  $n = 0
  do { Start-Sleep 3; $n++; docker info *> $null } until ($LASTEXITCODE -eq 0 -or $n -gt 60)
}
docker stop yunus_hoca_proje-db-1 *> $null
Set-Location "C:\Users\Renicames\Desktop\Okul\Mindex"
docker compose up -d db
docker ps --format "{{.Names}} {{.Status}}"
$os = Get-CimInstance Win32_OperatingSystem
"{0:N1} GB bos / {1:N1} GB" -f ($os.FreePhysicalMemory/1MB), ($os.TotalVisibleMemorySize/1MB)
