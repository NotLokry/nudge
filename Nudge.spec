# PyInstaller spec for Nudge (onedir, windowed). Build with build.ps1.
import os
from PyInstaller.utils.hooks import collect_all, collect_data_files

datas = [("nudge/ui", "nudge/ui")]  # nudge.app resolves Path(__file__).with_name("ui")
binaries, hiddenimports = [], []
for pkg in ("webview", "pystray", "faster_whisper", "ctranslate2", "onnxruntime",
            "sounddevice", "_sounddevice_data", "clr_loader", "pythonnet"):
    try:
        d, b, h = collect_all(pkg)
    except Exception:
        continue
    datas += d; binaries += b; hiddenimports += h

# CUDA DLLs from the pip nvidia-* wheels -> <base>\nvidia\<pkg>\bin (see speech._add_nvidia_dll_dirs).
# NUDGE_VARIANT=cpu leaves them out (~1.8 GB smaller); that build transcribes on the CPU.
import nvidia
for base in ([] if os.environ.get("NUDGE_VARIANT") == "cpu" else nvidia.__path__):
    for pkg in ("cublas", "cudnn"):
        bindir = os.path.join(base, pkg, "bin")
        if os.path.isdir(bindir):
            for f in os.listdir(bindir):
                if f.lower().endswith(".dll"):
                    binaries.append((os.path.join(bindir, f), f"nvidia/{pkg}/bin"))

a = Analysis(["nudge/__main__.py"], pathex=["."], binaries=binaries, datas=datas,
             hiddenimports=hiddenimports + ["clr"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Nudge", console=False,
          icon="packaging/nudge.ico")
coll = COLLECT(exe, a.binaries, a.datas, name="Nudge")
