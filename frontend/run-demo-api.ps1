<#
Demo API'yi (yalnız 127.0.0.1) taşınabilir PostgreSQL demo kümesiyle açar. Docker ve ana veritabanı kullanılmaz; göç uygulanmaz.
  .\frontend\run-demo-api.ps1                          # backups\qa-demo (yoksa oluşturulur), port 18002
  .\frontend\run-demo-api.ps1 -Validation              # port 18004
  .\frontend\run-demo-api.ps1 -ClusterDir backups\x    # var olan başka bir demo kümesi
  .\frontend\run-demo-api.ps1 -CheckOnly               # yalnız şema/arşiv denetimi (API başlatmaz, açtığı PG'yi kapatır)
  .\frontend\run-demo-api.ps1 -Stop                    # backups\qa-demo kümesini ve API'sini durdurur
Kümenin şeması kodun gerisindeyse betik durur ve bildirir. Arayüz: frontend klasöründe DERMAAI_FRONTEND_ENV=demo ile `npm run dev`.
#>
param([switch]$Validation, [string]$ClusterDir, [switch]$CheckOnly, [switch]$Stop)

$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    $python = '.\.venv\Scripts\python.exe'
    if (-not (Test-Path $python)) { throw 'Sanal ortam yok: .venv' }
    if ($Stop) {
        & $python -m scripts.qa_demo_env stop
        if ($LASTEXITCODE -ne 0) { throw 'Demo ortamı durdurulamadı.' }
        return
    }
    if (-not $ClusterDir) {
        $ClusterDir = 'backups\qa-demo'
        if (-not (Test-Path (Join-Path $ClusterDir 'creds.json'))) {
            if ($CheckOnly) { throw 'Demo kümesi henüz yok.' }
            # `start` kümeyi kurar ve API'yi arka planda 18002'de açar.
            & $python -m scripts.qa_demo_env start
            if ($LASTEXITCODE -ne 0) { throw 'Demo kümesi oluşturulamadı.' }
            return
        }
    }
    $arguments = @('-m', 'scripts.qa_demo_env', 'serve', '--dir', $ClusterDir)
    if ($Validation) { $arguments += @('--port', '18004') }
    if ($CheckOnly) { $arguments += '--check' }
    & $python @arguments
    if ($LASTEXITCODE -ne 0) { throw 'Demo API başlatılamadı.' }
} finally { Pop-Location }
