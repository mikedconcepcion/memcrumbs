# Runs the memcrumbs of this plugin from PowerShell, as bin/memcrumbs does from a shell. Nothing is downloaded.
# (No .cmd file: cmd.exe would read an & or a | inside an argument as a command of its own.)
$start = Join-Path (Split-Path $PSScriptRoot) 'start.py'
foreach ($python in 'python', 'py', 'python3', 'python3.14', 'python3.13', 'python3.12', 'python3.11') {
    if (-not (Get-Command $python -CommandType Application -ErrorAction SilentlyContinue)) { continue }
    & $python $start $PSCommandPath @args
    # 97: that Python is older than 3.11. 9009: the Microsoft Store's placeholder, which is no Python.
    if ($LASTEXITCODE -notin 97, 9009, 49) { exit $LASTEXITCODE }
}
'memcrumbs needs Python 3.11 or newer and found none. Tell the user: https://www.python.org/downloads/'
exit 3
