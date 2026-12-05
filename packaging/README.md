# Packaging Nudge

Build from the project root (venv with pyinstaller installed):

    powershell -File build.ps1

Output: `dist\Nudge-<version>-windows-gpu.zip` (bundles the NVIDIA CUDA DLLs, ~2 GB unzipped) and
`dist\Nudge-<version>-windows-cpu.zip` (no CUDA, transcribes on the CPU, ~250 MB unzipped).
The version comes from `nudge/__init__.py`.

The app is portable: data (reminders, settings, log, Whisper model) lives in `data\` next to
`Nudge.exe`, falling back to `%APPDATA%\Nudge` if that folder isn't writable. On first start it
copies an existing `%APPDATA%\Nudge\data.json`, and it adds/refreshes its Start-menu shortcut and
(if enabled) its startup entry to point at wherever the exe now is.

PyInstaller output (`build\out\<variant>`) is wiped on every build: never run Nudge from there.
The icon is regenerated from the tray design by `packaging\make_icon.py`.
`packaging\install_shortcut.ps1` is a manual fallback for the Start-menu shortcut.
