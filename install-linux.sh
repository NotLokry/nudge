#!/usr/bin/env bash
# Nudge on Linux (made for KDE Plasma; experimental). Run from the cloned repo: ./install-linux.sh
# Creates .venv here, installs Nudge into it, and adds Nudge to the application menu.
# Then start it from the menu, or: .venv/bin/python -m nudge
set -euo pipefail
cd "$(dirname "$0")"

python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' \
    || { echo "Nudge needs Python 3.12 or newer."; exit 1; }
[ -d .venv ] || python3 -m venv .venv \
    || { echo "Couldn't make a virtual environment. Kubuntu/Debian: sudo apt install python3-venv"; exit 1; }
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -e .

.venv/bin/python - <<'PY'
from pathlib import Path
from PIL import Image, ImageDraw
from nudge.linsys import autostart_command, data_home, ensure_start_menu_shortcut
icon = data_home() / "icons/hicolor/64x64/apps/nudge.png"
icon.parent.mkdir(parents=True, exist_ok=True)
img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
ImageDraw.Draw(img).ellipse((4, 4, 60, 60), fill="#F26B3A")
img.save(icon)
ensure_start_menu_shortcut(autostart_command())
print("Added Nudge to the application menu.")
PY

missing=()
command -v xprop >/dev/null || missing+=("xprop (fullscreen detection)")
command -v paplay >/dev/null || command -v pw-play >/dev/null || missing+=("paplay or pw-play (sounds)")
.venv/bin/python -c 'import sounddevice' 2>/dev/null || missing+=("PortAudio (voice input)")
if [ ${#missing[@]} -gt 0 ]; then
    echo
    echo "Optional pieces not found: ${missing[*]}"
    echo "  Kubuntu/Debian: sudo apt install x11-utils pulseaudio-utils libportaudio2"
    echo "  Fedora:         sudo dnf install xprop pulseaudio-utils portaudio"
    echo "  Arch:           sudo pacman -S xorg-xprop libpulse portaudio"
fi
echo
echo "Done. Start Nudge from the application menu, or: $(pwd)/.venv/bin/python -m nudge"
