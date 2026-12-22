param([Parameter(ValueFromRemainingArguments=$true)][string[]]$Arguments)
$ErrorActionPreference = 'Stop'
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$WslPath = (wsl.exe wslpath -a "$Here").Trim()
wsl.exe bash "$WslPath/run.sh" @Arguments
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
