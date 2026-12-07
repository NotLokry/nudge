"""Microphone recording and local Whisper transcription."""
import logging
import os
import threading
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16000
MAX_SECONDS = 60


class Recorder:
    def __init__(self):
        self._lock = threading.Lock()
        self._stream = None
        self._chunks = []
        self._audio = np.zeros(0, dtype="float32")
        self._timer = None

    @property
    def recording(self) -> bool:
        return self._stream is not None

    def start(self) -> None:
        import sounddevice as sd

        with self._lock:
            if self._stream is not None:
                return
            try:
                if sd.query_devices(kind="input") is None:
                    raise RuntimeError
                stream = sd.InputStream(
                    samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                    callback=lambda indata, *_: self._chunks.append(indata[:, 0].copy()))
                try:
                    stream.start()
                except Exception:
                    stream.close()
                    raise
            except Exception as e:
                raise RuntimeError("No microphone") from e
            self._chunks = []
            self._audio = np.zeros(0, dtype="float32")
            self._stream = stream
            self._timer = threading.Timer(MAX_SECONDS, self._auto_stop)
            self._timer.daemon = True
            self._timer.start()

    def _halt(self) -> None:
        """Close the stream and keep the audio for the next stop(). Caller holds the lock."""
        if self._stream is None:
            return
        self._stream.stop()
        self._stream.close()
        self._stream = None
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        if self._chunks:
            self._audio = np.concatenate(self._chunks)
        self._chunks = []

    def _auto_stop(self) -> None:
        with self._lock:
            self._halt()

    def stop(self) -> np.ndarray:
        # Each recording is handed out exactly once; later calls return empty audio.
        with self._lock:
            self._halt()
            audio, self._audio = self._audio, np.zeros(0, dtype="float32")
            return audio


def _add_nvidia_dll_dirs() -> bool:
    """Makes the pip/bundled CUDA DLLs loadable. False if there are none (CPU-only build)."""
    import sys

    if sys.platform != "win32":  # Linux: CTranslate2 finds CUDA through the system; just try (CPU fallback)
        return True
    found, bases = False, []
    try:
        import nvidia
        bases += list(nvidia.__path__)
    except ImportError:
        pass
    if getattr(sys, "frozen", False):  # PyInstaller: DLLs are bundled as <base>\nvidia\<pkg>\bin
        bases.append(os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)), "nvidia"))
    for base in bases:
        for pkg in ("cublas", "cudnn"):
            d = os.path.join(base, pkg, "bin")
            if os.path.isdir(d):
                os.add_dll_directory(d)
                os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
                found = True
    return found


MODEL_BYTES = 486_000_000  # Systran/faster-whisper-small on disk; ponytail: fixed, only for the % shown


def _folder_bytes(d: Path) -> int:
    return sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) if d.is_dir() else 0


class Transcriber:
    """Loads Whisper once. `status` drives the main window: idle | downloading | loading | ready | error."""

    def __init__(self, model_size: str = "small", models_dir: Path | None = None):
        self.model_size = model_size
        self.models_dir = Path(models_dir) if models_dir else None
        self.device = None
        self.status, self.progress, self.error = "idle", 0, ""
        self._model = None
        self._path = None
        self._lock = threading.Lock()

    def _run(self, model, audio, vad=True):
        segments, _ = model.transcribe(audio, language="en", vad_filter=vad)
        return " ".join(s.text.strip() for s in segments).strip()

    def _model_path(self) -> str:
        """Local model folder; downloads it (once) into models_dir with progress if needed.
        Already-cached copies (Nudge's own folder, then the user's Hugging Face cache) stay offline."""
        from faster_whisper.utils import download_model

        dirs = [str(self.models_dir)] if self.models_dir else []
        for cache in dirs + [None]:
            try:
                return download_model(self.model_size, local_files_only=True, cache_dir=cache)
            except Exception:
                pass
        self.status, self.progress = "downloading", 0
        done = threading.Event()

        def watch():  # the download has no progress hook: watch the folder grow instead
            while not done.wait(0.5):
                self.progress = min(99, round(_folder_bytes(self.models_dir) * 100 / MODEL_BYTES))
        if self.models_dir:
            self.models_dir.mkdir(parents=True, exist_ok=True)
            threading.Thread(target=watch, daemon=True).start()
        try:
            return download_model(self.model_size, cache_dir=dirs[0] if dirs else None)
        except Exception as e:
            raise ConnectionError("Couldn't download the speech model. Check your internet connection.") from e
        finally:
            done.set()

    def _new_model(self, **kw):
        from faster_whisper import WhisperModel
        return WhisperModel(self._path, **kw)

    def _load_cpu(self):
        self._model = self._new_model(device="cpu", compute_type="int8")
        self.device = "cpu"

    def warm_up(self) -> None:
        with self._lock:
            if self._model is not None:
                return
            try:
                self._path = self._path or self._model_path()
            except Exception as e:
                self.status, self.error = "error", str(e)
                raise
            self.status, self.error = "loading", ""
            if not _add_nvidia_dll_dirs():  # the slim CPU build ships no CUDA: don't even try
                self._load_cpu()
                self.status = "ready"
                logging.info("speech model ready on cpu (%s)", self._path)
                return
            try:
                model = self._new_model(device="cuda", compute_type="float16")
                # Construction can succeed while inference fails (missing DLLs). Probe with
                # vad_filter=False so the encoder really runs (VAD would drop pure silence).
                self._run(model, np.zeros(SAMPLE_RATE, dtype="float32"), vad=False)
                self._model, self.device = model, "cuda"
            except Exception as e:
                logging.warning("CUDA unavailable, falling back to CPU: %r", e)
                try:
                    self._load_cpu()
                except Exception as e2:
                    self.status, self.error = "error", f"Speech model couldn't load: {e2}"
                    raise
            self.status = "ready"
            logging.info("speech model ready on %s (%s)", self.device, self._path)

    def transcribe(self, audio: np.ndarray) -> str:
        self.warm_up()
        try:
            return self._run(self._model, audio)
        except Exception as e:
            if self.device != "cuda":
                raise
            logging.warning("CUDA transcribe failed, switching to CPU: %r", e)
            with self._lock:
                self._load_cpu()
            return self._run(self._model, audio)
