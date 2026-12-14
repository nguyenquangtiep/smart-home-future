param(
    [string]$Python = (Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe')
)

# Runs the focused basic-home backend tests against this checkout's src, without a database.
# Process environment changes are restored in finally; no values are printed.

$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$pythonPath = (Resolve-Path -LiteralPath $Python).Path
$src = Join-Path $repo 'src'
$files = @(
    'tests/integration/test_assistant_unsupported_device.py'
    'tests/integration/test_living_curtain_intent.py'
    'tests/integration/test_living_home_api.py'
    'tests/integration/test_demo_login_api.py'
    'tests/integration/test_homes_api.py'
)
$names = @('SMARTHOME_TEST_DATABASE_URL', 'SMARTHOME_REQUIRE_POSTGRES', 'PYTHONPATH', 'PYTHONDONTWRITEBYTECODE')
$saved = @{}
foreach ($name in $names) {
    $saved[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}

$code = 1
Push-Location $repo
try {
    # Passing $null removes the variable for the child process (an empty string would still be set).
    [Environment]::SetEnvironmentVariable('SMARTHOME_TEST_DATABASE_URL', $null, 'Process')
    [Environment]::SetEnvironmentVariable('SMARTHOME_REQUIRE_POSTGRES', $null, 'Process')
    [Environment]::SetEnvironmentVariable('PYTHONPATH', $src, 'Process')
    [Environment]::SetEnvironmentVariable('PYTHONDONTWRITEBYTECODE', '1', 'Process')

    & $pythonPath -B -m pytest -q -p no:cacheprovider @files
    $code = $LASTEXITCODE
}
finally {
    Pop-Location
    foreach ($name in $names) {
        [Environment]::SetEnvironmentVariable($name, $saved[$name], 'Process')
    }
}

exit $code
