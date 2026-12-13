<#
Bağımsız Trendyol motoru Docker yığını (compose.motor-konteyner.yml): ayrı compose projesi, kendi PostgreSQL'i ve birimleri.
  powershell -ExecutionPolicy RemoteSigned -File scripts\motor_docker.ps1 -Action <eylem>
  start | stop | status | restart | resume | logs
  account -Email <e-posta> [-Organization <ad>]   arayüz hesabı (parola sorulur)
  backup | verify-backup [-File ad] | restore -File ad -Evet
  autostart-install | autostart-remove | boot     Windows oturumu açılınca yığını ayağa kaldırır
Arayüz: varsayılan yerel HTTP (http://localhost:5180). Sır dosyasına DERMAAI_PUBLIC_ORIGIN, REACT_TLS_CERT, REACT_TLS_KEY ve
DERMAAI_FRONTEND_ENV=gercek eklenirse compose.react.yml ile HTTPS kullanılır.
Ana yığına, ana veritabanına ve pilota dokunmaz. Canlı tarama ve otomatik aktarım bu betikle açılamaz.
Sırlar ilk başlatmada backups\docker-motor\<proje>\.env içine üretilir (git dışı); birimle birlikte saklayın.
#>
[CmdletBinding()]
param(
    [ValidateSet('start','stop','status','restart','resume','logs','account','backup','verify-backup','restore','autostart-install','autostart-remove','boot')]
    [string]$Action = 'status',
    [string]$Project = 'dermaai-motor',
    [string]$EngineDir,
    [int]$ApiPort = 18060,
    [int]$WebPort = 5180,
    [string]$Email,
    [string]$Organization = 'Motor yerel',
    [string]$File,
    [switch]$Evet
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
if ($Project -notmatch '^dermaai-motor[a-z0-9_-]*$') { throw "Proje adı 'dermaai-motor' ile başlamalı (ana yığın korunur): $Project" }
if (!$EngineDir) { $EngineDir = Join-Path (Split-Path $root -Parent) 'dermaai-trendyol-engine' }
$stateDir = Join-Path $root "backups\docker-motor\$Project"
$envFile = Join-Path $stateDir '.env'
$backupDir = Join-Path $stateDir 'yedek'
$autostartName = "DermaAI Motor Docker Autostart ($Project)"
# Motorun lease.py varsayılanıyla aynı klasör: Windows toplayıcıları ve kapsayıcılar aynı kilidi görür.
$lockDir = if ($env:DERMAAI_TRENDYOL_KILIT) { $env:DERMAAI_TRENDYOL_KILIT } else { Join-Path $env:LOCALAPPDATA 'DermaAI\trendyol-lease' }
$label = 'com.dermaai.collector=trendyol-engine'
$services = @('db','redis','migrate','api','motor','worker','yedek','react')

function Invoke-Docker {
    # Windows PowerShell 5.1: yerel komutun stderr çıktısı hata sayılmasın; başarı yalnız çıkış koduyla ölçülür.
    $ErrorActionPreference = 'Continue'
    # İşleve borulanan metin kendiliğinden yerel komuta geçmez; açıkça aktarılır.
    if ($MyInvocation.ExpectingInput) { $input | & docker @args } else { & docker @args }
    if ($LASTEXITCODE) { throw "docker $($args[0..([Math]::Min(2, $args.Count - 1))] -join ' ') ... başarısız (kod $LASTEXITCODE)" }
}

function Get-WebFiles {
    if ((Test-Path $envFile) -and (Get-EnvValue 'REACT_TLS_CERT')) { return @((Join-Path $root 'compose.react.yml')) }
    return @((Join-Path $root 'compose.motor-react-yerel.yml'))
}

function Get-WebUrl {
    if (Get-EnvValue 'REACT_TLS_CERT') { return Get-EnvValue 'DERMAAI_PUBLIC_ORIGIN' }
    $port = Get-EnvValue 'DERMAAI_REACT_PORT'
    if (!$port) { $port = '5180' }
    return "http://localhost:$port"
}

function Invoke-Compose {
    $base = @('compose','-p',$Project,'--project-directory',$root,'--env-file',$envFile,
              '-f',(Join-Path $root 'docker-compose.yml'),'-f',(Join-Path $root 'compose.motor-konteyner.yml'))
    foreach ($web in @(Get-WebFiles)) { $base += @('-f', $web) }
    if ($MyInvocation.ExpectingInput) { $input | Invoke-Docker @base @args } else { Invoke-Docker @base @args }
}

function Test-Daemon {
    if (!(Get-Command docker -ErrorAction SilentlyContinue)) { return $false }
    $ErrorActionPreference = 'Continue'
    & docker version --format '{{.Server.Version}}' 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
}

function Get-ProjectContainers([string]$Service, [switch]$All) {
    $filters = @('--filter', "label=com.docker.compose.project=$Project")
    if ($Service) { $filters += @('--filter', "label=com.docker.compose.service=$Service") }
    if ($All) { $filters += '-a' }
    return @(Invoke-Docker ps --quiet @filters)
}

function Get-WindowsCollectors {
    # Windows tarafında etkin motor görevi ya da süreci: dosya kilidi kapsayıcıya geçmediği için ikisi birlikte çalışmaz.
    $found = @()
    $folder = [regex]::Escape($EngineDir)
    foreach ($task in @(Get-ScheduledTask -ErrorAction SilentlyContinue)) {
        $arguments = ($task.Actions | ForEach-Object { "$($_.Arguments) $($_.WorkingDirectory)" }) -join ' '
        $named = $task.TaskName -in @('DermaAI Independent Trendyol','DermaAI Trendyol Synthetic Test')
        if ($task.TaskName -like 'DermaAI Motor Docker Autostart*') { continue }
        if (($named -or $arguments -match $folder) -and "$($task.State)" -ne 'Disabled') { $found += "zamanlanmış görev '$($task.TaskName)' ($($task.State))" }
    }
    foreach ($process in @(Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'")) {
        if ($process.CommandLine -match 'engine\.py"?\s+(run|tick|loop)\b') { $found += "Windows motor süreci pid $($process.ProcessId)" }
    }
    return $found
}

function Assert-NoOtherCollector {
    $windows = @(Get-WindowsCollectors)
    if ($windows.Count) {
        throw "Windows tarafında motor etkin: $($windows -join '; '). Önce durdurun (motor klasöründe: .\run.ps1 -Action stop -Mode fixture|live; süreç bitsin)."
    }
    $other = @(Invoke-Docker ps --quiet --filter "label=$label")
    $mine = @(Get-ProjectContainers 'motor')
    if (@($other | Where-Object { $mine -notcontains $_ }).Count) { throw "Başka bir compose projesinde Trendyol motoru çalışıyor." }
}

function New-Secret([int]$Bytes = 24) {
    $buffer = New-Object byte[] $Bytes
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($buffer)
    return $buffer
}

function Initialize-EnvFile {
    if (Test-Path $envFile) { return }
    if (@(Invoke-Docker volume ls --quiet --filter "name=^${Project}_pgdata$").Count) {
        throw "Veritabanı birimi var ama sır dosyası yok: $envFile. Sırlar yeniden üretilmez; dosyayı yedekten geri koyun."
    }
    New-Item -ItemType Directory -Force $stateDir | Out-Null
    $hex = { ((New-Secret) | ForEach-Object { $_.ToString('x2') }) -join '' }
    $appPassword = & $hex
    $workerPassword = & $hex
    $lines = @(
        "POSTGRES_PASSWORD=$(& $hex)",
        "APP_DB_PASSWORD=$appPassword",
        "WORKER_DB_PASSWORD=$workerPassword",
        "DERMAAI_APP_DATABASE_URL=postgresql+psycopg://dermaai_api:$appPassword@db:5432/dermaai",
        "DERMAAI_WORKER_DATABASE_URL=postgresql+psycopg://dermaai_worker:$workerPassword@db:5432/dermaai",
        "SECRET_KEY=$(& $hex)",
        "FERNET_KEY=$([Convert]::ToBase64String((New-Secret 32)).Replace('+','-').Replace('/','_'))",
        "API_PORT=$ApiPort",
        "DERMAAI_REACT_PORT=$WebPort"
    )
    [IO.File]::WriteAllLines($envFile, $lines)
    Write-Host "Sırlar üretildi: $envFile"
}

function Get-EnvValue([string]$Name) {
    $line = @(Get-Content $envFile | Where-Object { $_ -like "$Name=*" })[0]
    if ($line) { return $line.Substring($Name.Length + 1) }
}

function Set-DatabaseRoles {
    # Kısıtlı roller compose dosyalarında oluşturulmaz (docs/DEPLOYMENT.md); parolalar komut satırına değil stdin'e yazılır.
    $OutputEncoding = [Text.Encoding]::ASCII
    foreach ($pair in @(@('dermaai_api','APP_DB_PASSWORD'), @('dermaai_worker','WORKER_DB_PASSWORD'))) {
        $exists = Invoke-Compose exec -T db psql -U dermaai -d dermaai -Atc "select 1 from pg_roles where rolname='$($pair[0])'"
        $verb = if ($exists -eq '1') { 'ALTER' } else { 'CREATE' }
        "$verb ROLE $($pair[0]) LOGIN PASSWORD '$(Get-EnvValue $pair[1])';" | Invoke-Compose exec -T db psql -q -v ON_ERROR_STOP=1 -U dermaai -d dermaai
        $ready = Invoke-Compose exec -T db psql -U dermaai -d dermaai -Atc "select rolcanlogin from pg_roles where rolname='$($pair[0])'"
        if ($ready -ne 't') { throw "Veritabanı rolü oluşturulamadı: $($pair[0])" }
    }
}

function Backup-Database { Invoke-Compose exec -T yedek sh /yedek.sh al }

function Initialize-Folders {
    New-Item -ItemType Directory -Force $backupDir, $lockDir | Out-Null
}

function Assert-PortFree([string]$Service, [int]$Port, [string]$Setting) {
    if (!@(Get-ProjectContainers $Service).Count -and (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)) {
        throw "Port $Port kullanımda. $envFile içindeki $Setting değerini değiştirin."
    }
}

function Assert-Installed {
    if (!(Test-Path $envFile)) { throw "Docker yığını '$Project' kurulmamış; önce -Action start." }
}

function Start-Stack([switch]$NoBuild) {
    Assert-NoOtherCollector
    Initialize-EnvFile
    Initialize-Folders
    Assert-PortFree 'api' ([int](Get-EnvValue 'API_PORT')) 'API_PORT'
    if (!(Get-EnvValue 'REACT_TLS_CERT')) { Assert-PortFree 'react' ([int](([uri](Get-WebUrl)).Port)) 'DERMAAI_REACT_PORT' }
    if (!$NoBuild) { Invoke-Compose build api motor react }
    Invoke-Compose up -d --wait db redis
    Set-DatabaseRoles
    Invoke-Compose up -d @services
    Invoke-Compose up -d --wait api react motor
    Write-Host "Hazır: API http://127.0.0.1:$(Get-EnvValue 'API_PORT')/hazir  ·  Arayüz $(Get-WebUrl)"
}

function Get-LockHolder {
    $latest = Get-ChildItem $lockDir -Filter 'lease.*' -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -Last 1
    if (!$latest) { return 'hiç alınmadı' }
    try { $lease = Get-Content $latest.FullName -Raw | ConvertFrom-Json } catch { return 'okunamadı' }
    if ($lease.released) { return 'boşta' }
    return "tutuluyor ya da sahibi sustu (sahip $($lease.host), pid $($lease.pid))"
}

function Show-Status {
    $windows = @(Get-WindowsCollectors)
    Write-Host "Windows motor görevi/süreci: $(if ($windows.Count) { $windows -join '; ' } else { 'yok' })"
    Write-Host "Toplayıcı kilidi: $(Get-LockHolder)"
    $task = Get-ScheduledTask -TaskName $autostartName -ErrorAction SilentlyContinue
    Write-Host "Otomatik açılış görevi: $(if ($task) { "$($task.State)" } else { 'kayıtlı değil' })"
    $docker = Join-Path $env:APPDATA 'Docker\settings-store.json'
    if (Test-Path $docker) { Write-Host "Docker Desktop oturum açılışında başlar: $([bool](Get-Content $docker -Raw | ConvertFrom-Json).AutoStart)" }
    if (!(Test-Path $envFile)) { Write-Host "Docker yığını '$Project' kurulmamış."; return }
    Invoke-Compose ps -a --format 'table {{.Service}}\t{{.Status}}\t{{.Ports}}'
    $port = Get-EnvValue 'API_PORT'
    if (@(Get-ProjectContainers 'api').Count) {
        try { Write-Host "API http://127.0.0.1:$port/hazir : $((Invoke-RestMethod "http://127.0.0.1:$port/hazir" -TimeoutSec 5).durum)" } catch { Write-Host "API http://127.0.0.1:$port yanıt vermiyor" }
        Write-Host "Arayüz: $(Get-WebUrl)"
    }
    if (@(Get-ProjectContainers 'motor').Count) {
        $json = (Invoke-Compose exec -T motor python engine.py status --mode fixture) -join "`n" | ConvertFrom-Json
        Write-Host "Motor (sentetik): running=$($json.running) stop=$($json.stop_requested) urun=$($json.catalog.products) sonraki=$($json.next_task_at)"
    }
    $backup = Get-ChildItem $backupDir -Filter '*.dump' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime | Select-Object -Last 1
    Write-Host "Son yedek: $(if ($backup) { "$($backup.Name) ($($backup.LastWriteTime))" } else { 'yok' })"
}

function Select-Backup {
    if ($File) { $name = Split-Path $File -Leaf }
    else { $name = (Get-ChildItem $backupDir -Filter '*.dump' | Sort-Object LastWriteTime | Select-Object -Last 1).Name }
    if (!$name -or $name -notmatch '^dermaai_[0-9TZ]+\.dump$' -or !(Test-Path (Join-Path $backupDir $name))) { throw "Yedek bulunamadı: $backupDir" }
    return $name
}

function Register-Autostart {
    Assert-Installed
    $arguments = '-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "{0}" -Action boot -Project {1} -EngineDir "{2}"' -f $PSCommandPath, $Project, $EngineDir
    $taskAction = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arguments -WorkingDirectory $root
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    Register-ScheduledTask -TaskName $autostartName -Action $taskAction -Trigger $trigger -Settings $settings -Description 'DermaAI Trendyol motoru Docker yığınını oturum açılışında başlatır (canlı kapalı)' -Force | Out-Null
    Write-Host "Kayıt edildi: $autostartName. Docker Desktop'ın 'Start when you sign in' ayarını da açın."
}

function Start-AfterLogin {
    Assert-Installed
    Start-Transcript -Path (Join-Path $stateDir 'boot.log') -Force | Out-Null
    try {
        if (!(Test-Daemon)) {
            $desktop = Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'
            if (Test-Path $desktop) { Start-Process $desktop }
            $deadline = (Get-Date).AddMinutes(10)
            while (!(Test-Daemon)) {
                if ((Get-Date) -gt $deadline) { throw 'Docker 10 dakikada hazır olmadı.' }
                Start-Sleep -Seconds 5
            }
        }
        Start-Stack -NoBuild
    } finally { Stop-Transcript | Out-Null }
}

if ($Action -notin @('boot','status','autostart-remove') -and !(Test-Daemon)) { throw 'Docker çalışmıyor. Docker Desktop''ı başlatın.' }

# Kabuktan gelen değişkenler compose'ta sır dosyasını ezer; canlıyı açabilecek olanlar sabitlenir. Sonunda geri yüklenir.
$forced = @{ DERMAAI_MOTOR_KAYNAK = $EngineDir; DERMAAI_MOTOR_MOD = 'fixture'; DERMAAI_MOTOR_AUTOSYNC = 'false'
             TRENDYOL_PUBLIC_COLLECTION_ENABLED = 'false'; DERMAAI_EXTERNAL_AI_ENABLED = 'false'
             DERMAAI_KILIT_KLASORU = $lockDir; DERMAAI_YEDEK_KLASORU = $backupDir }
$cleared = @('POSTGRES_USER','POSTGRES_PASSWORD','POSTGRES_DB','DERMAAI_APP_DATABASE_URL','DERMAAI_WORKER_DATABASE_URL','SECRET_KEY','FERNET_KEY',
             'API_PORT','BIND_ADDR','DERMAAI_REACT_PORT','DERMAAI_PUBLIC_ORIGIN','DERMAAI_FRONTEND_ENV','REACT_TLS_CERT','REACT_TLS_KEY','REACT_HTTPS_PORT',
             'DERMAAI_YEDEK_ARALIK_SAAT','DERMAAI_YEDEK_SAKLA_GUN','ANTHROPIC_API_KEY','COMPOSE_PROJECT_NAME','COMPOSE_FILE','COMPOSE_PROFILES')
$saved = @{}
foreach ($name in @($forced.Keys) + $cleared) { $saved[$name] = [Environment]::GetEnvironmentVariable($name) }
try {
    foreach ($name in $cleared) { [Environment]::SetEnvironmentVariable($name, $null) }
    foreach ($name in $forced.Keys) { [Environment]::SetEnvironmentVariable($name, $forced[$name]) }
    switch ($Action) {
        'start'   { Start-Stack }
        'boot'    { Start-AfterLogin }
        'status'  {
            if (Test-Daemon) { Show-Status } else { Write-Host 'Docker çalışmıyor.' }
        }
        'logs'    { Assert-Installed; Invoke-Compose logs --tail 60 api worker motor yedek react }
        'stop'    {
            if (!(Test-Path $envFile)) { Write-Host "Docker yığını '$Project' kurulmamış."; break }
            Invoke-Compose stop -t 30 motor worker react api yedek redis db
            Write-Host 'Durduruldu; birimler ve veriler korunur.'
        }
        'resume'  {
            Assert-NoOtherCollector
            Assert-Installed
            Invoke-Compose up -d --wait motor
            Invoke-Compose exec -T motor python engine.py start --mode fixture
        }
        'restart' {
            Assert-NoOtherCollector
            if (@(Get-ProjectContainers 'db').Count) {
                Initialize-Folders
                Invoke-Compose up -d --wait db yedek
                Backup-Database
                Invoke-Compose stop -t 30 motor worker react api
            }
            Start-Stack
        }
        'account' {
            Assert-Installed
            if (!$Email) { throw '-Email gerekli.' }
            Invoke-Compose exec api python -m dermaai.cli create-account --organizasyon $Organization --eposta $Email
        }
        'backup'        { Assert-Installed; Initialize-Folders; Backup-Database }
        'verify-backup' { Assert-Installed; Invoke-Compose exec -T yedek sh /yedek.sh dogrula (Select-Backup) }
        'restore' {
            Assert-Installed
            Assert-NoOtherCollector
            if (!$File -or !$Evet) { throw 'Geri yükleme için -File <yedek adı> ve -Evet gerekir. Mevcut veritabanı yeniden adlandırılıp saklanır.' }
            $name = Select-Backup
            Invoke-Compose exec -T yedek sh /yedek.sh dogrula $name      # bozuk yedek, hizmetler durmadan reddedilir
            Backup-Database
            Invoke-Compose stop -t 30 motor worker react api
            Invoke-Compose exec -T yedek sh /yedek.sh yukle $name
            Start-Stack -NoBuild
        }
        'autostart-install' { Register-Autostart }
        'autostart-remove'  {
            if (Get-ScheduledTask -TaskName $autostartName -ErrorAction SilentlyContinue) { Unregister-ScheduledTask -TaskName $autostartName -Confirm:$false; Write-Host 'Otomatik açılış görevi kaldırıldı.' }
        }
    }
} finally {
    foreach ($name in $saved.Keys) { [Environment]::SetEnvironmentVariable($name, $saved[$name]) }
}
