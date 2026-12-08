# Local V4 acceptance environment (Windows PowerShell). Isolated PostgreSQL in Docker,
# the existing migration and demo-seed commands, the API and the built web app.
#
# Usage (from the repository root):
#   .\scripts\acceptance\acceptance.ps1 -Command init     # first time: container, schema, demo data
#   .\scripts\acceptance\acceptance.ps1 -Command start    # start database, API window, web window
#   .\scripts\acceptance\acceptance.ps1 -Command status   # what is running
#   .\scripts\acceptance\acceptance.ps1 -Command stop     # stop API, web and database; data is kept
#
# Never touches other containers, volumes or databases. Never deletes the acceptance volume.
# Credentials are generated once into .acceptance\ (git-ignored) and never printed.
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("init", "start", "status", "stop")]
    [string]$Command,
    [string]$LanIp = ""
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Dir = Join-Path $Root ".acceptance"
$EnvFile = Join-Path $Dir "postgres.env"
$Container = "smarthome-v4-acceptance-db"
$Volume = "smarthome-v4-acceptance-data"
$DbPort = 55432
$ApiPort = 8000
$WebPort = 4173
$DbUser = "smarthome_acceptance"
$DbName = "smarthome_acceptance"

function New-Secret {
    $bytes = New-Object byte[] 24
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return ([Convert]::ToBase64String($bytes) -replace "[+/=]", "x")
}

function Ensure-Credentials {
    if (Test-Path $EnvFile) { return }
    New-Item -ItemType Directory -Force -Path $Dir | Out-Null
    $lines = @(
        "POSTGRES_USER=$DbUser",
        "POSTGRES_PASSWORD=$(New-Secret)",
        "POSTGRES_DB=$DbName",
        "SMARTHOME_DEMO_OWNER_PASSWORD=$(New-Secret)",
        "SMARTHOME_DEMO_MEMBER_PASSWORD=$(New-Secret)",
        "SMARTHOME_DEMO_GUEST_PASSWORD=$(New-Secret)"
    )
    Set-Content -Path $EnvFile -Value $lines -Encoding ascii
    Write-Host "Created local credentials in .acceptance\ (not committed)."
}

function Read-Credentials {
    $values = @{}
    foreach ($line in Get-Content $EnvFile) {
        if ($line -match "^([A-Z_]+)=(.*)$") { $values[$matches[1]] = $matches[2] }
    }
    return $values
}

function Get-DbUrl($c) {
    return "postgresql://$($c.POSTGRES_USER):$($c.POSTGRES_PASSWORD)@127.0.0.1:$DbPort/$($c.POSTGRES_DB)"
}

function Set-ApiEnv($c, [string]$environment, [string]$lan) {
    foreach ($key in $c.Keys) { Set-Item -Path "env:$key" -Value $c[$key] }
    $origins = "http://localhost:$WebPort,http://127.0.0.1:$WebPort"
    if ($lan) { $origins += ",http://$lan`:$WebPort" }
    $env:SMARTHOME_ENVIRONMENT = $environment
    $env:SMARTHOME_DATABASE_URL = Get-DbUrl $c
    $env:SMARTHOME_ALLOWED_ORIGINS = $origins
    $env:SMARTHOME_COOKIE_SECURE = "false"
    $env:SMARTHOME_DEV_IDENTITY_ENABLED = "false"
}

function Wait-Database {
    for ($i = 0; $i -lt 30; $i++) {
        docker exec $Container pg_isready -U $DbUser -d $DbName *> $null
        if ($LASTEXITCODE -eq 0) { return }
        Start-Sleep -Seconds 2
    }
    throw "PostgreSQL did not become ready. Check: docker logs $Container"
}

function Start-Database {
    $exists = docker ps -a --filter "name=^$Container$" --format "{{.Names}}"
    $c = Read-Credentials
    if (-not $exists) {
        docker run -d --name $Container --restart unless-stopped `
            -e "POSTGRES_USER=$($c.POSTGRES_USER)" -e "POSTGRES_PASSWORD=$($c.POSTGRES_PASSWORD)" `
            -e "POSTGRES_DB=$($c.POSTGRES_DB)" `
            -p "127.0.0.1:${DbPort}:5432" -v "${Volume}:/var/lib/postgresql/data" `
            postgres:16-alpine | Out-Null
    } else {
        docker start $Container | Out-Null
    }
    Wait-Database
}

function Invoke-Python($args_) {
    Push-Location $Root
    try { & python @args_ } finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { throw "python $($args_ -join ' ') failed" }
}

function Initialize-Database {
    Ensure-Credentials
    $apiUp = Get-NetTCPConnection -LocalPort $ApiPort -State Listen -ErrorAction SilentlyContinue
    if ($apiUp) { throw "The API is running on port $ApiPort. Run '-Command stop' first: seeding needs the application stopped." }
    Start-Database
    $c = Read-Credentials
    # Schema: the existing migration command.
    Set-ApiEnv $c "local" ""
    Invoke-Python @("-m", "smarthome.persistence", "upgrade")
    # Simulated home and demo accounts with passwords: the existing public-demo seed. Its gate
    # only runs in environment "staging", so the seed command alone uses that value. The database
    # is local and isolated; the API itself runs as "local".
    Set-ApiEnv $c "staging" ""
    $env:SMARTHOME_DEMO_SEED_ENABLED = "true"
    $env:SMARTHOME_COOKIE_SECURE = "true"
    Invoke-Python @("-m", "smarthome.persistence", "seed-public-demo")
    Remove-Item Env:SMARTHOME_DEMO_SEED_ENABLED -ErrorAction SilentlyContinue
    Write-Host "Database ready. Demo accounts: owner, member, guest (passwords in .acceptance\, not printed)."
}

function Start-Api($lan) {
    # The child process reads the git-ignored credentials file itself, so no secret appears on
    # its command line. Only the public origin list is passed.
    $origins = "http://localhost:$WebPort,http://127.0.0.1:$WebPort"
    if ($lan) { $origins += ",http://$lan`:$WebPort" }
    $envFileLiteral = $EnvFile.Replace("'", "''")
    $cmd = "cd '$Root'; " +
        "Get-Content '$envFileLiteral' | ForEach-Object { if (`$_ -match '^([A-Z_]+)=(.*)$') { Set-Item -Path ('env:' + `$matches[1]) -Value `$matches[2] } }; " +
        "`$env:SMARTHOME_ENVIRONMENT='local'; " +
        "`$env:SMARTHOME_DATABASE_URL='postgresql://' + `$env:POSTGRES_USER + ':' + `$env:POSTGRES_PASSWORD + '@127.0.0.1:$DbPort/' + `$env:POSTGRES_DB; " +
        "`$env:SMARTHOME_DEMO_LOGIN_ENABLED='true'; " +
        "`$env:SMARTHOME_DEV_IDENTITY_ENABLED='false'; " +
        "`$env:SMARTHOME_COOKIE_SECURE='false'; " +
        "`$env:SMARTHOME_ALLOWED_ORIGINS='$origins'; " +
        "python -m uvicorn smarthome.api.main:app --host 127.0.0.1 --port $ApiPort"
    Start-Process powershell -ArgumentList "-NoExit", "-Command", $cmd -WindowStyle Normal | Out-Null
}

function Start-Web {
    $webDir = Join-Path $Root "web"
    $cmd = "cd '$webDir'; npm ci; npm run build; npx vite preview --host 0.0.0.0 --port $WebPort --strictPort"
    Start-Process powershell -ArgumentList "-NoExit", "-Command", $cmd -WindowStyle Normal | Out-Null
}

function Stop-OwnedPort($port, [string]$marker) {
    # Only processes started from this repository (command line contains the marker) are stopped.
    $pids = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique
    foreach ($p in $pids) {
        $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$p" -ErrorAction SilentlyContinue
        if ($proc -and $proc.CommandLine -and $proc.CommandLine -like "*$marker*") {
            Stop-Process -Id $p -Force -ErrorAction SilentlyContinue
        }
    }
}

function Show-Status {
    $db = docker ps --filter "name=^$Container$" --format "{{.Status}}"
    Write-Host ("Database container: " + $(if ($db) { $db } else { "not running" }))
    $api = try { (Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$ApiPort/api/v1/auth/demo-options" -TimeoutSec 5).StatusCode } catch { "not running" }
    Write-Host "API (port $ApiPort): $api"
    $web = try { (Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$WebPort/" -TimeoutSec 5).StatusCode } catch { "not running" }
    Write-Host "Web (port $WebPort): $web"
}

switch ($Command) {
    "init" { Initialize-Database }
    "start" {
        Ensure-Credentials
        Start-Database
        Start-Api $LanIp
        Start-Web
        Write-Host "Opening API and web windows. Desktop: http://localhost:$WebPort/  Phone (same Wi-Fi): http://<this PC IP>:$WebPort/"
    }
    "status" { Show-Status }
    "stop" {
        Stop-OwnedPort $ApiPort "smarthome.api.main:app"
        Stop-OwnedPort $WebPort "vite"
        docker stop $Container *> $null
        Write-Host "Stopped API, web and database. Volume '$Volume' and .acceptance\ are kept."
    }
}
