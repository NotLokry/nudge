# Builds dist\Nudge\Nudge.exe (PyInstaller onedir) and refreshes the Start-menu shortcut.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$py = '.\.venv\Scripts\python.exe'
& $py packaging\make_icon.py
& $py -m PyInstaller Nudge.spec --noconfirm --clean
if ($LASTEXITCODE) { throw 'PyInstaller failed' }
$mb = [math]::Round((Get-ChildItem dist\Nudge -Recurse | Measure-Object Length -Sum).Sum / 1MB)
Write-Host "Built dist\Nudge\Nudge.exe ($mb MB folder)"
& powershell -NoProfile -ExecutionPolicy Bypass -File packaging\install_shortcut.ps1
