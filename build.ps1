# Builds the portable downloads: dist\Nudge-<version>-windows-gpu.zip and -cpu.zip.
# PyInstaller output goes to build\out (wiped on every build) — never run Nudge from there:
# the portable app keeps its data next to the exe. Unzip a download somewhere and run it.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$py = '.\.venv\Scripts\python.exe'
$version = & $py -c "import nudge; print(nudge.__version__)"
& $py packaging\make_icon.py
New-Item -ItemType Directory -Force dist | Out-Null
foreach ($variant in 'gpu', 'cpu') {
    $env:NUDGE_VARIANT = $variant
    $out = "build\out\$variant"
    & $py -m PyInstaller Nudge.spec --noconfirm --clean --distpath $out --workpath "build\work\$variant"
    if ($LASTEXITCODE) { throw "PyInstaller failed ($variant)" }
    Copy-Item packaging\README-portable.txt "$out\Nudge\README.txt"
    Copy-Item LICENSE, TERMS.md, PRIVACY.md, THIRD_PARTY_NOTICES.md "$out\Nudge\"
    $zip = "dist\Nudge-$version-windows-$variant"
    # Python's zipfile handles >2 GB (ZIP64); Compress-Archive in Windows PowerShell does not
    & $py -c "import shutil, sys; shutil.make_archive(sys.argv[1], 'zip', sys.argv[2], 'Nudge')" $zip $out
    $mb = [math]::Round((Get-Item "$zip.zip").Length / 1MB)
    Write-Host "Built $zip.zip ($mb MB)"
}
Remove-Item Env:NUDGE_VARIANT
