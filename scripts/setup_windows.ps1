<#
.SYNOPSIS
  Set up the Python (CPU) part of Hospital-RIS / MAHDRL on native Windows.

.DESCRIPTION
  Creates .venv-windows with Python 3.11 and the pinned packages from
  requirements.lock.txt, except the Linux-only ns-3 wheel and its cppyy
  dependencies. The existing .venv (a Linux environment on the original
  laptop) is never touched.

  Native Windows cannot build or run the ns-3 packet simulator. Use WSL2 with
  scripts/setup_linux.sh --no-pacman (after apt-installing the build tools),
  or the CachyOS laptop, for every ns-3 experiment.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
  powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1 -DryRun
#>
param([switch]$DryRun, [string]$Python = "py -3.11")

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Venv = Join-Path $Root ".venv-windows"
$VenvPy = Join-Path $Venv "Scripts\python.exe"

function Invoke-Step([string]$Command) {
    Write-Host "+ $Command"
    if (-not $DryRun) {
        Invoke-Expression $Command
        if ($LASTEXITCODE -ne 0) { throw "failed ($LASTEXITCODE): $Command" }
    }
}

if (-not (Test-Path $VenvPy)) {
    Invoke-Step "$Python -m venv `"$Venv`""
}
Invoke-Step "& `"$VenvPy`" -m pip install --upgrade pip"

$LinuxOnly = '^(ns3|cppyy|cppyy-backend|cppyy-cling|CPyCppyy)=='
$Filtered = Join-Path $Venv "requirements.windows.txt"
if (-not $DryRun) {
    Get-Content (Join-Path $Root "requirements.lock.txt") |
        Where-Object { $_ -notmatch $LinuxOnly } |
        Set-Content -Encoding ascii $Filtered
}
Write-Host "  (requirements.lock.txt without ns3/cppyy -> $Filtered)"
Invoke-Step "& `"$VenvPy`" -m pip install --extra-index-url https://download.pytorch.org/whl/cpu -r `"$Filtered`""
Invoke-Step "& `"$VenvPy`" -m pip install --no-deps -e `".[dev,hospital]`""
Invoke-Step "& `"$VenvPy`" scripts\verify_environment.py"

Write-Host ""
Write-Host "Use: .venv-windows\Scripts\python.exe scripts\reproduce_all_results.py --list"
Write-Host "ns-3 experiments require Linux (CachyOS laptop or WSL2)."
