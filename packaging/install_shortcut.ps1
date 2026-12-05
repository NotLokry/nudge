# Manual fallback: creates/updates the Start-menu shortcut "Nudge" -> the given Nudge.exe.
# (Nudge.exe does this itself on every start.)  Usage: install_shortcut.ps1 C:\path\to\Nudge\Nudge.exe
param([Parameter(Mandatory)][string]$Exe)
if (-not (Test-Path $Exe)) { throw "Missing $Exe" }
$Exe = (Resolve-Path $Exe).Path
$lnk = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Nudge.lnk'
$sc = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$sc.TargetPath = $Exe
$sc.WorkingDirectory = Split-Path $Exe
$sc.IconLocation = "$Exe,0"
$sc.Description = 'Nudge reminders'
$sc.Save()
Write-Host "Shortcut: $lnk -> $Exe"
