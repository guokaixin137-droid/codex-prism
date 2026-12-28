# Run from a source checkout. Needs Python 3.11+ and Node.js 22.
# Builds both firmware profiles. Does not open COM ports or register login tasks.
$ErrorActionPreference = 'Stop'
$oldHome = $env:CODEX_HOME
$oldEncoding = $env:PYTHONUTF8
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    $env:CODEX_HOME = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString('N'))
    $env:PYTHONUTF8 = '1'
    & .\install.ps1 doctor --lang en
    if ($LASTEXITCODE) { throw 'Doctor failed' }
    & .\install.ps1 build --profile prism50
    if ($LASTEXITCODE) { throw 'prism50 build failed' }
    & .\.venv\Scripts\python.exe -B -m unittest -q
    if ($LASTEXITCODE) { throw 'Desktop or protocol checks failed' }
    & .\.venv\Scripts\python.exe -B tools/check_preview.py
    if ($LASTEXITCODE) { throw 'Loopback preview failed' }
    & node --test tests/live.js
    if ($LASTEXITCODE) { throw 'Browser checks failed' }
    & .\install.ps1 build --profile square240 --lang zh
    if ($LASTEXITCODE) { throw 'square240 build failed' }
} finally {
    $env:CODEX_HOME = $oldHome
    $env:PYTHONUTF8 = $oldEncoding
    Pop-Location
}
