# Native Windows launcher for Windows PowerShell 5.1 and PowerShell 7.
# Pass arguments as an array. Never evaluate a command string.
$ErrorActionPreference = 'Stop'
$zh = [Globalization.CultureInfo]::CurrentUICulture.TwoLetterISOLanguageName -eq 'zh'
if ($env:CLAUDECODE -eq '1') {
    [Console]::Error.WriteLine('不支持 Claude。此安装器拒绝在 Claude Code 环境中运行。')
    [Console]::Error.WriteLine('Claude is unsupported. This installer refuses to run in Claude Code.')
    exit 2
}

function Test-PrismPython {
    param([string]$Path, [string[]]$Options = @())
    try {
        & $Path @Options -I -B -c 'import sys, venv; sys.exit(sys.version_info < (3,11))' 1>$null 2>$null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$launcherArgs = @()
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    $python = $null
    $py = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($py) {
        foreach ($version in @('-3.12', '-3')) {
            if (Test-PrismPython -Path $py.Source -Options @($version)) {
                $python = $py.Source
                $launcherArgs = @($version)
                break
            }
        }
    }
    if (-not $python) {
        $exe = Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($exe -and (Test-PrismPython -Path $exe.Source)) { $python = $exe.Source }
    }
}
if (-not $python) {
    if ($zh) {
        [Console]::Error.WriteLine('请先安装 64 位 Python 3.12（含 venv），然后重新打开 PowerShell。')
    } else {
        [Console]::Error.WriteLine('Install 64-bit Python 3.12 with venv, then reopen PowerShell.')
    }
    exit 1
}
$commandArgs = @($args)
if (-not $commandArgs.Count) { $commandArgs = @('--help') }
& $python @launcherArgs -X utf8 -B (Join-Path $PSScriptRoot 'install.py') @commandArgs
exit $LASTEXITCODE
