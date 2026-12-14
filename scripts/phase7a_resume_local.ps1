# Phase 7A local review-and-run loop. Two independent modes; run one per invocation.
#
#   FullPostgres  Isolated PostgreSQL 18 cluster in a fresh temp folder, bundled .venv pytest,
#                 test DSN passed only through the pytest child environment, capped at 40 minutes.
#   MemberPostgres Same isolated cluster, but pytest runs exactly two named member-regression tests
#                 (test_confirmation_lifecycle_6b and test_personalization_6d). Passes only with exactly
#                 two passed cases, no fail, error, skip or xfail, and a captured exit code 0. Capped at 10 minutes.
#
# Both modes: fresh temp artifact folder, free loopback ports, inherited SMARTHOME_* variables
# cleared from this process only, owned processes stopped on exit, status.json written at each stage.
# The ephemeral password is never placed in arguments or endpoints and is redacted from retained text.
# This script does not change release gates, commit, install, push, deploy or touch devices.

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('FullPostgres', 'MemberPostgres')]
    [string]$Mode,

    [string]$PgBin = 'C:\Program Files\PostgreSQL\18\bin',

    [int]$TimeoutMinutes = 40
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repo

$runId = [guid]::NewGuid().ToString('N').Substring(0, 12)
$tempRoot = Join-Path $env:TEMP ("smart-home-7a-{0}-{1}" -f $Mode, $runId)
New-Item -ItemType Directory -Path $tempRoot | Out-Null
$statusPath = Join-Path $tempRoot 'status.json'
$venvPy = Join-Path $repo '.venv\Scripts\python.exe'

$status = [ordered]@{
    mode        = $Mode
    runId       = $runId
    artifactDir = $tempRoot
    head        = $null
    stage       = 'starting'
    updatedUtc  = $null
    exit        = $null
    cleanup     = $null
    verdict     = $null
    details     = $null
    notes       = @()
}

# Holds the one-time password while it exists, so every status write can redact it.
$script:redactValue = $null

function Save-Status {
    param([string]$Stage)
    if ($Stage) { $script:status.stage = $Stage }
    $script:status.updatedUtc = (Get-Date).ToUniversalTime().ToString('o')
    $json = ($script:status | ConvertTo-Json -Depth 8)
    if (-not [string]::IsNullOrEmpty($script:redactValue)) { $json = $json.Replace($script:redactValue, '<redacted>') }
    Set-Content -LiteralPath $statusPath -Value $json -Encoding UTF8
}

function Invoke-Cleanup {
    # Runs one teardown action. A failure is returned as text and never stops the next action.
    param([string]$Name, [scriptblock]$Action)
    try { return (& $Action) }
    catch { return ("{0} cleanup failed: {1}" -f $Name, $_.Exception.Message) }
}

function Remove-PasswordFile {
    param([string]$Path)
    try {
        if (-not (Test-Path -LiteralPath $Path)) { return 'absent' }
        Remove-Item -LiteralPath $Path -Force -ErrorAction Stop
        if (Test-Path -LiteralPath $Path) { return 'delete-failed: file still present' }
        return 'deleted'
    }
    catch { return ("delete-failed: {0}" -f $_.Exception.Message) }
}

function Add-Note {
    param([string]$Text)
    $script:status.notes = @($script:status.notes) + $Text
    Save-Status
}

function Join-Args {
    param([string[]]$Items)
    return (($Items | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' ')
}

function Get-FreeLoopbackPort {
    $listener = New-Object System.Net.Sockets.TcpListener -ArgumentList @([System.Net.IPAddress]::Loopback, 0)
    $listener.Start()
    $port = $listener.LocalEndpoint.Port
    $listener.Stop()
    return $port
}

function Clear-InheritedSmarthomeEnv {
    # Affects only this PowerShell process; the parent shell keeps its variables.
    Get-ChildItem -Path Env: | Where-Object { $_.Name -like 'SMARTHOME_*' } | ForEach-Object {
        Remove-Item -LiteralPath ('Env:' + $_.Name)
    }
}

function Start-OwnedProcess {
    param(
        [string]$FilePath,
        [string[]]$ArgumentList,
        [string]$WorkingDirectory,
        [hashtable]$EnvValues = @{},
        [string]$StdOut,
        [string]$StdErr
    )
    $previous = @{}
    foreach ($key in $EnvValues.Keys) {
        $previous[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
        [Environment]::SetEnvironmentVariable($key, [string]$EnvValues[$key], 'Process')
    }
    try {
        $argString = Join-Args -Items $ArgumentList
        $proc = Start-Process -FilePath $FilePath -ArgumentList $argString -WorkingDirectory $WorkingDirectory `
            -RedirectStandardOutput $StdOut -RedirectStandardError $StdErr -PassThru -WindowStyle Hidden
    }
    finally {
        foreach ($key in $EnvValues.Keys) {
            [Environment]::SetEnvironmentVariable($key, $previous[$key], 'Process')
        }
    }
    return $proc
}

function Get-OwnedDescendants {
    # Child processes found by parent PID. A child counts only if it was created after the owned root started.
    # Returns $null when the process table cannot be read, so the caller records the gap and still stops the root.
    param([int]$ParentId, [datetime]$NotBefore, [int]$Depth = 0)
    if ($Depth -gt 8) { return , @() }
    try {
        $children = @(Get-CimInstance -ClassName Win32_Process -Filter ("ParentProcessId={0}" -f $ParentId) -ErrorAction Stop)
    }
    catch { return $null }
    $found = New-Object System.Collections.ArrayList
    foreach ($child in $children) {
        if ($child.CreationDate -lt $NotBefore) { continue }
        [void]$found.Add([int]$child.ProcessId)
        $below = Get-OwnedDescendants -ParentId ([int]$child.ProcessId) -NotBefore $NotBefore -Depth ($Depth + 1)
        if ($null -ne $below) { foreach ($id in $below) { [void]$found.Add([int]$id) } }
    }
    return , @($found)
}

function Stop-OwnedTree {
    # Stops the process handle this script started and its verified descendants. Each step is independent.
    # It never looks up or stops a process by name.
    param($Proc)
    if ($null -eq $Proc) { return 'not-started' }
    try {
        if ($Proc.HasExited) { return 'already-exited' }
        $rootStart = $Proc.StartTime
    }
    catch { return ("root state unreadable: {0}" -f $_.Exception.Message) }

    $notes = @()
    $children = Get-OwnedDescendants -ParentId $Proc.Id -NotBefore $rootStart
    if ($null -eq $children) { $notes += 'child enumeration unavailable (process table not readable)'; $children = @() }

    $killed = 0
    $failed = 0
    foreach ($childId in $children) {
        try {
            $child = Get-Process -Id $childId -ErrorAction Stop
            if ($child.StartTime -ge $rootStart) { $child.Kill(); $killed += 1 }
            else { $notes += 'child with earlier start time skipped' }
        }
        catch { $failed += 1 }
    }

    try {
        $Proc.Kill()
        $rootResult = 'root stopped'
    }
    catch {
        $rootResult = ("root stop failed: {0}" -f $_.Exception.Message)
    }
    return ("{0}; children stopped={1} failed={2}; {3}" -f $rootResult, $killed, $failed, ($notes -join ' '))
}

function Get-JunitSummary {
    # Counts every test case by category. Skips and xfails are reported separately from clean passes.
    param([string]$XmlPath)
    if (-not (Test-Path -LiteralPath $XmlPath)) { return $null }
    try { $xml = [xml](Get-Content -LiteralPath $XmlPath -Raw) }
    catch { return $null }
    $counts = [ordered]@{
        declaredTests = 0; testCases = 0; passed = 0; failed = 0; errors = 0; skipped = 0; xfailed = 0
    }
    foreach ($suite in $xml.SelectNodes('//testsuite')) {
        $counts['declaredTests'] += [int]$suite.GetAttribute('tests')
    }
    $skipReasons = New-Object System.Collections.ArrayList
    foreach ($case in $xml.SelectNodes('//testcase')) {
        $counts['testCases'] += 1
        $failure = $case.SelectSingleNode('failure')
        $error = $case.SelectSingleNode('error')
        $skip = $case.SelectSingleNode('skipped')
        if ($null -ne $failure) { $counts['failed'] += 1 }
        elseif ($null -ne $error) { $counts['errors'] += 1 }
        elseif ($null -ne $skip) {
            if ($skip.GetAttribute('type') -eq 'pytest.xfail') { $counts['xfailed'] += 1 } else { $counts['skipped'] += 1 }
            if ($skipReasons.Count -lt 60) {
                $message = [string]$skip.GetAttribute('message')
                if ($message.Length -gt 300) { $message = $message.Substring(0, 300) }
                [void]$skipReasons.Add(("{0} | {1}" -f $case.GetAttribute('name'), $message))
            }
        }
        else { $counts['passed'] += 1 }
    }
    $counts['countMatchesDeclared'] = ($counts['declaredTests'] -eq $counts['testCases'])
    $counts['skipReasons'] = @($skipReasons)
    return $counts
}

function Read-PytestExitMarker {
    # Reads the return code the launcher writes after pytest.main() returns. Only an integer 0-255 is valid.
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return @{ state = 'absent'; code = $null } }
    try {
        $doc = Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json
        $value = $doc.pytest_exit
        if (($value -is [int]) -and $value -ge 0 -and $value -le 255) { return @{ state = 'valid'; code = [int]$value } }
    }
    catch { }
    return @{ state = 'malformed'; code = $null }
}

function Remove-SecretFromArtifacts {
    # Replaces the one-time password in every retained text artifact before the run ends.
    param([string]$Root, [string]$Secret)
    if ([string]::IsNullOrEmpty($Secret)) { return 0 }
    $changed = 0
    $unreadable = 0
    $pattern = [regex]::Escape($Secret)
    foreach ($file in @(Get-ChildItem -LiteralPath $Root -Recurse -File -Include *.log, *.xml, *.json, *.txt)) {
        try {
            $text = Get-Content -LiteralPath $file.FullName -Raw
            if ($null -ne $text -and $text -match $pattern) {
                ($text -replace $pattern, '<redacted>') | Set-Content -LiteralPath $file.FullName -Encoding UTF8 -NoNewline
                $changed += 1
            }
        }
        catch { $unreadable += 1 }
    }
    return ("{0} file(s) redacted, {1} unreadable" -f $changed, $unreadable)
}

# ---------------------------------------------------------------------------
# Common setup
# ---------------------------------------------------------------------------
try {
    $status.head = (& git -C $repo rev-parse --short HEAD)
}
catch {
    $status.head = 'unavailable'
}
Clear-InheritedSmarthomeEnv
Save-Status -Stage 'preflight'

if (-not (Test-Path -LiteralPath $venvPy)) {
    $status.verdict = 'BLOCKED'
    Add-Note 'bundled .venv Python not found'
    Save-Status -Stage 'blocked'
    Write-Output "BLOCKED: status at $statusPath"
    exit 2
}

# ---------------------------------------------------------------------------
# Mode: FullPostgres
# ---------------------------------------------------------------------------
$initdb = Join-Path $PgBin 'initdb.exe'
$pgCtl = Join-Path $PgBin 'pg_ctl.exe'
$postgres = Join-Path $PgBin 'postgres.exe'
$pgIsReady = Join-Path $PgBin 'pg_isready.exe'
$pgMissing = @($initdb, $pgCtl, $postgres, $pgIsReady) | Where-Object { -not (Test-Path -LiteralPath $_) }
if ($pgMissing.Count -gt 0) {
    $status.verdict = 'BLOCKED'
    Add-Note 'PostgreSQL 18 binaries not found at the given PgBin folder'
    Save-Status -Stage 'blocked'
    Write-Output "BLOCKED: status at $statusPath"
    exit 2
}
$versionLine = ''
try { $versionLine = ((& $postgres --version) | Out-String) } catch { $versionLine = '' }
if ($versionLine -notmatch 'PostgreSQL\) 18\.') {
    $status.verdict = 'BLOCKED'
    Add-Note 'postgres binary is not version 18'
    Save-Status -Stage 'blocked'
    Write-Output "BLOCKED: status at $statusPath"
    exit 2
}

$pgPort = Get-FreeLoopbackPort
$pgUser = 'smarthome_isolated'
$dataDir = Join-Path $tempRoot 'pgdata'
$pwFile = Join-Path $tempRoot 'init-password.tmp'
$baseTemp = Join-Path $tempRoot 'pytest-basetemp'
$junit = Join-Path $tempRoot 'junit.xml'
$pytestLog = Join-Path $tempRoot 'pytest.log'
# MemberPostgres only: a private launcher calls pytest.main() and writes its return code to a fresh marker.
$launcher = Join-Path $tempRoot 'phase7a_pytest_launcher.py'
$exitMarker = Join-Path $tempRoot 'pytest-exit-marker.json'
# MemberPostgres runs exactly these two existing tests and nothing else. FullPostgres runs the full suite.
$memberNodeIds = @(
    'tests/unit/test_confirmation_lifecycle_6b.py::test_a_member_downgraded_after_approval_cannot_execute_the_plan',
    'tests/unit/test_personalization_6d.py::test_removing_a_member_deletes_their_preference_for_that_home'
)
$selection = if ($Mode -eq 'MemberPostgres') { @($memberNodeIds) } else { @('full suite') }
$details = [ordered]@{ pgPort = $pgPort; pgUser = $pgUser; artifacts = $tempRoot; selection = $selection }
$status.details = $details
$pw = $null
$pg = $null
$pytest = $null

try {
    # One-time password, written to a file that only initdb reads. It never appears in arguments or logs.
    $bytes = New-Object byte[] 32
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $pw = ([Convert]::ToBase64String($bytes)) -replace '[^A-Za-z0-9]', ''
    $script:redactValue = $pw
    Set-Content -LiteralPath $pwFile -Value $pw -NoNewline -Encoding ASCII

    Save-Status -Stage 'initdb'
    $init = Start-Process -FilePath $initdb -ArgumentList (Join-Args -Items @(
            '-D', $dataDir, '-U', $pgUser, '-A', 'scram-sha-256', '--pwfile', $pwFile,
            '--encoding=UTF8', '--no-locale')) `
        -Wait -PassThru -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $tempRoot 'initdb.log') -RedirectStandardError (Join-Path $tempRoot 'initdb.err.log')
    if ($init.ExitCode -ne 0) { throw ("initdb exited with code {0}" -f $init.ExitCode) }
    # Removed here after a successful init, and again in the finally block after any failure.
    $details['passwordFileAfterInit'] = Remove-PasswordFile -Path $pwFile
    if ($details['passwordFileAfterInit'] -ne 'deleted') { throw 'init password file could not be deleted' }

    Add-Content -LiteralPath (Join-Path $dataDir 'postgresql.conf') -Value @(
        "listen_addresses = '127.0.0.1'",
        "port = $pgPort",
        "unix_socket_directories = ''"
    )

    Save-Status -Stage 'postgres-starting'
    $pg = Start-Process -FilePath $postgres -ArgumentList (Join-Args -Items @('-D', $dataDir)) `
        -PassThru -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $tempRoot 'postgres.out.log') -RedirectStandardError (Join-Path $tempRoot 'postgres.err.log')

    $ready = $false
    $deadline = (Get-Date).AddSeconds(60)
    while (-not $ready -and (Get-Date) -lt $deadline -and -not $pg.HasExited) {
        & $pgIsReady -h 127.0.0.1 -p $pgPort -U $pgUser -d postgres -t 2 | Out-Null
        if ($LASTEXITCODE -eq 0) { $ready = $true } else { Start-Sleep -Seconds 1 }
    }
    if (-not $ready) { throw 'PostgreSQL did not accept connections on its loopback port within 60 seconds' }

    # The DSN is a child-process environment value only. It is never an argument.
    $dsn = "postgresql://${pgUser}:${pw}@127.0.0.1:${pgPort}/postgres"
    Save-Status -Stage 'pytest-starting'
    $pytestEnv = @{ SMARTHOME_TEST_DATABASE_URL = $dsn; SMARTHOME_REQUIRE_POSTGRES = '1'; PYTHONDONTWRITEBYTECODE = '1' }
    if ($Mode -eq 'MemberPostgres') {
        $launcherLines = @(
            'import json',
            'import os',
            'import pathlib',
            'import sys',
            'repo = os.environ["PHASE7A_REPO"]',
            'sys.path.insert(0, repo)',
            'os.chdir(repo)',
            'import pytest',
            'code = int(pytest.main(sys.argv[1:]))',
            'pathlib.Path(os.environ["PHASE7A_EXIT_MARKER"]).write_text(json.dumps({"pytest_exit": code}), encoding="utf-8")',
            'sys.exit(code)'
        )
        Set-Content -LiteralPath $launcher -Value $launcherLines -Encoding ASCII
        $pytestEnv['PHASE7A_REPO'] = $repo
        $pytestEnv['PHASE7A_EXIT_MARKER'] = $exitMarker
        $pytestArgs = @($launcher, '-q', '-rfEs', '-p', 'no:cacheprovider', "--basetemp=$baseTemp", "--junitxml=$junit") + $memberNodeIds
    }
    else {
        $pytestArgs = @('-m', 'pytest', '-q', '-rfEs', '-p', 'no:cacheprovider', "--basetemp=$baseTemp", "--junitxml=$junit")
    }
    $pytest = Start-OwnedProcess -FilePath $venvPy `
        -ArgumentList $pytestArgs `
        -WorkingDirectory $repo `
        -EnvValues $pytestEnv `
        -StdOut $pytestLog -StdErr (Join-Path $tempRoot 'pytest.err.log')
    $dsn = $null
    Save-Status -Stage 'pytest-running'

    $limitMinutes = if ($Mode -eq 'MemberPostgres') { [Math]::Min($TimeoutMinutes, 10) } else { [Math]::Min($TimeoutMinutes, 40) }
    if (-not $pytest.WaitForExit($limitMinutes * 60 * 1000)) {
        $details.pytestTimeout = Invoke-Cleanup -Name 'pytest' -Action { Stop-OwnedTree -Proc $pytest }
        $status.verdict = 'NOT_GREEN'
        Add-Note ("pytest exceeded the {0}-minute cap; its owned tree was stopped" -f $limitMinutes)
    }
    else {
        # The exit code is read only after an unbounded wait has returned, so the process has finished.
        # A missing exit code is recorded as unknown. It is never inferred from the JUnit report.
        [void]$pytest.WaitForExit()
        $pytest.Refresh()
        $exitCode = $pytest.ExitCode
        $status.exit = $exitCode
        $totals = Get-JunitSummary -XmlPath $junit
        $details.junit = $totals
        # Verdict rules. A clean result needs exit code 0, zero failures and errors, and zero skips and xfails.
        # Skips and xfails are never reported as a clean pass. No verdict here is a gate approval.
        if ($Mode -eq 'MemberPostgres') {
            # The pytest return marker is the exit source for this mode. It must be valid, and a native exit code must agree.
            # Exactly the two named tests must pass. Any other outcome is not a pass, and nothing is inferred from JUnit alone.
            $marker = Read-PytestExitMarker -Path $exitMarker
            $details.pytestExitMarker = $marker.state
            if ($marker.state -eq 'valid') { $details.pytestReturnCode = $marker.code }
            if ($marker.state -ne 'valid') { $status.verdict = 'INCONCLUSIVE'; Add-Note 'pytest return marker absent or malformed; the run cannot be confirmed' }
            elseif ($null -ne $exitCode -and [int]$exitCode -ne $marker.code) { $status.verdict = 'INCONCLUSIVE'; Add-Note 'native process exit code and pytest return marker disagree' }
            elseif ($null -eq $totals) { $status.verdict = 'NOT_GREEN'; Add-Note 'JUnit report missing or unreadable' }
            elseif ($totals['testCases'] -ne 2 -or $totals['passed'] -ne 2 -or -not $totals['countMatchesDeclared']) { $status.verdict = 'NOT_GREEN'; Add-Note 'member selection did not produce exactly two passing test cases' }
            elseif ($marker.code -ne 0 -or $totals['failed'] -gt 0 -or $totals['errors'] -gt 0 -or $totals['skipped'] -gt 0 -or $totals['xfailed'] -gt 0) { $status.verdict = 'NOT_GREEN' }
            else { $status.verdict = 'PASS_MEMBER_TWO' }
        }
        elseif ($null -eq $exitCode) { $status.verdict = 'INCONCLUSIVE'; Add-Note 'pytest exit code was not captured; the run cannot be confirmed' }
        elseif ($null -eq $totals) { $status.verdict = 'NOT_GREEN'; Add-Note 'JUnit report missing or unreadable' }
        elseif ($totals['testCases'] -eq 0) { $status.verdict = 'NOT_GREEN'; Add-Note 'JUnit report contains zero test cases; an empty run is not evidence' }
        elseif (-not $totals['countMatchesDeclared']) { $status.verdict = 'NOT_GREEN'; Add-Note 'JUnit declared test count does not match the test cases present' }
        elseif ($exitCode -ne 0 -or $totals['failed'] -gt 0 -or $totals['errors'] -gt 0) { $status.verdict = 'NOT_GREEN' }
        elseif ($totals['skipped'] -gt 0 -or $totals['xfailed'] -gt 0) { $status.verdict = 'PASS_WITH_SKIPS_OR_XFAIL' }
        else { $status.verdict = 'PASS_CLEAN_NO_SKIPS' }
    }
}
catch {
    Add-Note ("postgres run stopped: " + $_.Exception.Message)
    if ($null -eq $status.verdict) { $status.verdict = 'INCONCLUSIVE' }
}
finally {
    # Each teardown step runs independently. Failures are recorded and never block the next step.
    $status.gateApproval = 'not granted by this script; the owner decides gate and acceptance status'
    $cleanup = [ordered]@{}
    $cleanup['pytest'] = Invoke-Cleanup -Name 'pytest' -Action { Stop-OwnedTree -Proc $pytest }
    $cleanup['passwordFile'] = Invoke-Cleanup -Name 'password file' -Action { Remove-PasswordFile -Path $pwFile }
    # Graceful stop of only this cluster, selected by its own data directory. No immediate mode, no process kill.
    $cleanup['postgres'] = Invoke-Cleanup -Name 'postgres' -Action {
        if ($null -eq $pg) { return 'not-started' }
        if ($pg.HasExited) { return 'already-exited' }
        if (-not (Test-Path -LiteralPath $dataDir)) { return 'data directory missing; cluster not stopped by script' }
        $ctl = Start-Process -FilePath $pgCtl -ArgumentList (Join-Args -Items @('stop', '-D', $dataDir, '-m', 'fast', '-w', '-t', '60')) `
            -Wait -PassThru -WindowStyle Hidden `
            -RedirectStandardOutput (Join-Path $tempRoot 'pg_ctl-stop.log') -RedirectStandardError (Join-Path $tempRoot 'pg_ctl-stop.err.log')
        [void]$pg.WaitForExit(5000)
        if ($ctl.ExitCode -eq 0 -and $pg.HasExited) { return 'stopped-graceful' }
        return 'stop-failed; cluster left for review, not force-killed'
    }
    $cleanup['secretScrubbed'] = Invoke-Cleanup -Name 'scrub' -Action { Remove-SecretFromArtifacts -Root $tempRoot -Secret $pw }
    $pw = $null
    $cleanup['clusterRetained'] = $dataDir
    $cleanup['logsRetained'] = $tempRoot
    $status.cleanup = $cleanup
    Invoke-Cleanup -Name 'status' -Action { Save-Status -Stage 'complete' } | Out-Null
    $script:redactValue = $null
}
Write-Output ("{0} verdict: {1}; status: {2}" -f $Mode, $status.verdict, $statusPath)
if ($status.verdict -eq 'PASS_CLEAN_NO_SKIPS' -or $status.verdict -eq 'PASS_MEMBER_TWO') { exit 0 } else { exit 1 }
