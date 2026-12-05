"""Microphone recording and local Whisper transcription."""
import logging
import os
import threading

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


def _add_nvidia_dll_dirs() -> None:
    import sys

    bases = []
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


class Transcriber:
    def __init__(self, model_size: str = "small"):
        self.model_size = model_size
        self.device = None
        self._model = None
        self._lock = threading.Lock()

    def _run(self, model, audio, vad=True):
        segments, _ = model.transcribe(audio, language="en", vad_filter=vad)
        return " ".join(s.text.strip() for s in segments).strip()

    def _new_model(self, **kw):
        from faster_whisper import WhisperModel

        try:  # cached model: stay offline (no update check against huggingface on every launch)
            return WhisperModel(self.model_size, local_files_only=True, **kw)
        except Exception:
            return WhisperModel(self.model_size, **kw)  # first run: one-time download

    def _load_cpu(self):
        self._model = self._new_model(device="cpu", compute_type="int8")
        self.device = "cpu"

    def warm_up(self) -> None:
        with self._lock:
            if self._model is not None:
                return
            _add_nvidia_dll_dirs()
            try:
                model = self._new_model(device="cuda", compute_type="float16")
                # Construction can succeed while inference fails (missing DLLs). Probe with
                # vad_filter=False so the encoder really runs (VAD would drop pure silence).
                self._run(model, np.zeros(SAMPLE_RATE, dtype="float32"), vad=False)
                self._model, self.device = model, "cuda"
            except Exception as e:
                logging.warning("CUDA unavailable, falling back to CPU: %r", e)
                self._load_cpu()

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
