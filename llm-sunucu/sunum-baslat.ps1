# Sunum için: veritabanı + API + arayüz (gerçek veri). LLM sunucuları gerekmez.
# Tarayıcıda http://localhost:5173 açılır; <araştırmacı e-postası> ile giriş yapın
# (parola: C:\Users\Renicames\mindex-llm\researcher-hesap.txt).
$root = "C:\Users\Renicames\Desktop\Okul\Mindex"

# Ani kapanmadan kalan bozuk Docker soketleri Docker'ın açılmasını engeller: klasörleri kenara al.
$ts = Get-Date -Format "MMddHHmmss"
foreach ($d in "$env:LOCALAPPDATA\Docker\run", "$env:LOCALAPPDATA\docker-secrets-engine") {
  if (Test-Path $d) { Rename-Item $d "$d.stale-$ts" -ErrorAction SilentlyContinue; New-Item -ItemType Directory $d -Force | Out-Null }
}
Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe"
do { Start-Sleep 3; docker info *> $null } until ($LASTEXITCODE -eq 0)

# Eski projenin veritabanı aynı portu kullanır; açıksa kapat (verisi silinmez).
docker stop yunus_hoca_proje-db-1 *> $null
Set-Location $root; docker compose up -d db

"VITE_USE_MOCKS=false`nVITE_API_PROXY=http://127.0.0.1:8000" | Set-Content -Encoding ascii "$root\frontend\.env.development.local"
Start-Process powershell.exe -WorkingDirectory "$root\backend" -WindowStyle Minimized -ArgumentList '-NoProfile','-Command','python -m uv run mindex serve --port 8000'
Start-Process powershell.exe -WorkingDirectory "$root\frontend" -WindowStyle Minimized -ArgumentList '-NoProfile','-Command','npm run dev -- --port 5173 --strictPort'
Start-Sleep 10
Start-Process "http://localhost:5173/studies/031d081b-8654-4735-b6c5-8bf4049e6135"
