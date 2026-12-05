# Creates/updates the Start-menu shortcut "Nudge" -> dist\Nudge\Nudge.exe
$root = Split-Path $PSScriptRoot -Parent
$exe  = Join-Path $root 'dist\Nudge\Nudge.exe'
$ico  = Join-Path $PSScriptRoot 'nudge.ico'
if (-not (Test-Path $exe)) { throw "Missing $exe - run build.ps1 first" }
$lnk = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Nudge.lnk'
$sc = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$sc.TargetPath = $exe
$sc.WorkingDirectory = Split-Path $exe
$sc.IconLocation = "$ico,0"
$sc.Description = 'Nudge reminders'
$sc.Save()
Write-Host "Shortcut: $lnk -> $exe"
