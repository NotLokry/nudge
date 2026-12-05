"""Auto-update from GitHub Releases.

Check: one anonymous request to api.github.com (no account, no personal data; User-Agent is just
"Nudge/<version>"). Install (portable Nudge.exe only): download the release zip for this build
(gpu/cpu), unpack it next to the app, then a tiny PowerShell helper waits for Nudge to quit, copies
the new files over the old ones — never touching the `data` folder — and starts Nudge again.
Running from source can't update itself: it opens the release page instead."""
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request
import zipfile
from pathlib import Path

from nudge import REPO, __version__

log = logging.getLogger(__name__)
API = f"https://api.github.com/repos/{REPO}/releases/latest"
HEADERS = {"User-Agent": f"Nudge/{__version__}", "Accept": "application/vnd.github+json"}


def version_tuple(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def is_newer(tag: str, current: str = __version__) -> bool:
    try:
        return version_tuple(tag) > version_tuple(current)
    except ValueError:
        return False


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def variant() -> str:
    """gpu if this build ships the CUDA DLLs, else cpu."""
    base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return "gpu" if (base / "nvidia").is_dir() else "cpu"


def pick_asset(release: dict, kind: str) -> dict | None:
    return next((a for a in release.get("assets", []) if a.get("name", "").endswith(f"windows-{kind}.zip")), None)


def fetch_latest(timeout: float = 10) -> dict:
    req = urllib.request.Request(API, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


class Updater:
    """State the UI reads: status idle | available | downloading | ready | error | none."""

    def __init__(self):
        self.status, self.version, self.page, self.error, self.progress = "idle", "", "", "", 0
        self._release = None
        self._lock = threading.Lock()

    def view(self) -> dict:
        return {"status": self.status, "version": self.version, "page": self.page, "error": self.error,
                "progress": self.progress, "current": __version__, "can_install": frozen()}

    def check(self) -> dict:
        with self._lock:
            try:
                rel = fetch_latest()
            except Exception as e:
                log.info("update check failed: %r", e)
                self.status, self.error = "error", "Couldn't reach GitHub to check for updates."
                return self.view()
            tag = rel.get("tag_name", "")
            self.page = rel.get("html_url", f"https://github.com/{REPO}/releases")
            if tag and is_newer(tag):
                self._release, self.version, self.status, self.error = rel, tag.lstrip("v"), "available", ""
            else:
                self.status, self.version, self.error = "none", tag.lstrip("v"), ""
            return self.view()

    def download_and_install(self, quit_app) -> None:
        """Runs in a thread. On success calls quit_app(); the helper script restarts Nudge."""
        rel = self._release
        asset = pick_asset(rel, variant()) if rel else None
        if not (frozen() and asset):
            self.status, self.error = "error", "No download for this version — use the release page."
            return
        app = Path(sys.executable).parent
        work = Path(tempfile.mkdtemp(prefix="nudge-update-"))
        try:
            self.status, self.progress = "downloading", 0
            zip_path = work / asset["name"]
            req = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent": HEADERS["User-Agent"]})
            with urllib.request.urlopen(req, timeout=30) as r, open(zip_path, "wb") as f:
                total, got = int(r.headers.get("Content-Length") or asset.get("size") or 0), 0
                while chunk := r.read(1 << 20):
                    f.write(chunk)
                    got += len(chunk)
                    self.progress = min(99, got * 100 // total) if total else 0
            with zipfile.ZipFile(zip_path) as z:
                z.extractall(work / "new")
            new = work / "new" / "Nudge"
            if not (new / "Nudge.exe").is_file():
                raise RuntimeError("the download doesn't contain Nudge.exe")
            self.status = "ready"
            _launch_helper(os.getpid(), new, app, work)
            quit_app()
        except Exception as e:
            log.exception("update failed")
            self.status, self.error = "error", f"Update failed: {e}"
            shutil.rmtree(work, ignore_errors=True)


def _launch_helper(pid: int, new: Path, app: Path, work: Path) -> None:
    """Waits for Nudge to exit, mirrors the new files over the app folder except `data`, restarts."""
    q = lambda s: str(s).replace("'", "''")  # noqa: E731 — PowerShell single-quote escaping
    script = work / "apply-update.ps1"
    script.write_text(
        f"$ErrorActionPreference='SilentlyContinue'\n"
        f"Wait-Process -Id {pid} -Timeout 60\n"
        f"Start-Sleep -Milliseconds 500\n"
        # plain copy over the top (/MIR would delete data\); stale old files are left, never loaded
        f"robocopy '{q(new)}' '{q(app)}' /E /XD '{q(app / 'data')}' /R:3 /W:1 /NFL /NDL /NJH /NJS | Out-Null\n"
        f"Start-Process -FilePath '{q(app / 'Nudge.exe')}'\n"
        f"Start-Sleep -Seconds 5\n"
        f"Remove-Item -Recurse -Force '{q(work)}'\n",
        encoding="utf-8")
    subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
                      "-File", str(script)], creationflags=0x08000000 | 0x00000008)  # NO_WINDOW | DETACHED
