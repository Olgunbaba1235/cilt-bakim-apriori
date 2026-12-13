param([switch]$Validation)

$ErrorActionPreference = 'Stop'
$demoPort = if ($Validation) { 18004 } else { 18002 }
Push-Location (Join-Path $PSScriptRoot '..')
try {
    $settings = docker compose config --format json | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0) { throw 'DermaAI Compose yapılandırması okunamadı.' }
    $configured = [string]$settings.services.api.environment.DATABASE_URL
    if ($configured -notmatch '@db:5432/dermaai$') { throw 'Beklenen yerel PostgreSQL yapılandırması bulunamadı.' }
    $env:DATABASE_URL = $configured -replace '@db:5432/dermaai$', '@127.0.0.1:15433/dermaai_demo'
    $secret = [string]$settings.services.api.environment.SECRET_KEY
    if ($secret.Length -lt 32) { throw 'Yerel JWT anahtarı eksik.' }
    $hmac = [Security.Cryptography.HMACSHA256]::new([Text.Encoding]::UTF8.GetBytes($secret))
    try {
        $env:SECRET_KEY = [Convert]::ToBase64String($hmac.ComputeHash([Text.Encoding]::UTF8.GetBytes('DermaAI isolated demo JWT v1')))
    } finally { $hmac.Dispose() }
    $env:FERNET_KEY = ''
    $env:DERMAAI_ENV = 'development'
    $env:DERMAAI_FILE_IMPORT_MODE = 'demo'
    $env:ANTHROPIC_API_KEY = ''
    $env:DERMAAI_EXTERNAL_AI_ENABLED = 'false'
    $env:TRENDYOL_PUBLIC_COLLECTION_ENABLED = 'false'
    $env:REDIS_URL = ''
    $env:TRUST_PROXY_HEADERS = 'false'
    $env:OPENBLAS_NUM_THREADS = '1'
    $env:OMP_NUM_THREADS = '1'
    @'
from sqlalchemy import text
from dermaai.db.session import oturum

with oturum() as session:
    if session.scalar(text("SELECT current_database()")) != "dermaai_demo":
        raise SystemExit("Unexpected database")
    if session.scalar(text("SELECT version_num FROM alembic_version")) != "0009":
        raise SystemExit("Demo database requires migration 0009")
    if not session.scalar(text("SELECT count(*) FROM scans WHERE karantina IS TRUE")):
        raise SystemExit("Quarantined demo archive is missing")
'@ | .\.venv\Scripts\python.exe -
    if ($LASTEXITCODE -ne 0) { throw 'İzole demo veritabanı doğrulanamadı.' }
    .\.venv\Scripts\python.exe -m uvicorn dermaai.api.main:app --host 127.0.0.1 --port $demoPort --no-access-log --no-proxy-headers
    if ($LASTEXITCODE -ne 0) { throw 'Demo API başlatılamadı.' }
} finally { Pop-Location }
