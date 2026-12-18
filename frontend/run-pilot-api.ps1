<#
Pilot API'yi (yalnız 127.0.0.1, gerçek mod; demo ve karantina verisi yok) başlatır. Ana veritabanına dokunmaz; göç uygulamaz.
  .\frontend\run-pilot-api.ps1                  # port 18020 (backups\pilot\pilot.db)
  .\frontend\run-pilot-api.ps1 -Port 18021      # farklı yerel port
  .\frontend\run-pilot-api.ps1 -CheckOnly       # yalnız şema/hazırlık denetimi (API başlatmaz)
Arayüz: frontend klasöründe $env:DERMAAI_FRONTEND_API='http://127.0.0.1:18020'; npm run dev (port 5173).
#>
param([int]$Port = 18020, [switch]$CheckOnly)

$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    $python = '.\.venv\Scripts\python.exe'
    if (-not (Test-Path $python)) { throw 'Sanal ortam yok: .venv' }
    $arguments = @('-m', 'scripts.pilot_env', 'serve', "$Port")
    if ($CheckOnly) { $arguments += '--check' }
    & $python @arguments
    if ($LASTEXITCODE -ne 0) { throw 'Pilot API başlatılamadı veya şema uyuşmadı.' }
} finally { Pop-Location }
