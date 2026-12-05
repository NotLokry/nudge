# Packaging Nudge

Build (from the project root, venv with pyinstaller installed):

    powershell -File build.ps1

Output: `dist\Nudge\Nudge.exe` (PyInstaller onedir, ~1.2 GB, mostly CUDA DLLs). Start it by running the exe
or via the Start-menu shortcut "Nudge" (build.ps1 creates it; rerun `packaging\install_shortcut.ps1` to refresh).
The icon is regenerated from the tray design by `packaging\make_icon.py`. Whisper models are not bundled;
they download to the Hugging Face cache on first use.
