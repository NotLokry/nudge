"""Microphone recording and local Whisper transcription."""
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
                stream.start()
            except Exception as e:
                raise RuntimeError("No microphone") from e
            self._chunks = []
            self._stream = stream
            self._timer = threading.Timer(MAX_SECONDS, self.stop)
            self._timer.daemon = True
            self._timer.start()

    def stop(self) -> np.ndarray:
        # Lock makes the auto-stop timer and a UI stop() safe; the second caller
        # just gets the stored audio.
        with self._lock:
            if self._stream is not None:
                self._stream.stop()
                self._stream.close()
                self._stream = None
                if self._timer is not None:
                    self._timer.cancel()
                    self._timer = None
                self._audio = (np.concatenate(self._chunks) if self._chunks
                               else np.zeros(0, dtype="float32"))
                self._chunks = []
            return self._audio


def _add_nvidia_dll_dirs() -> None:
    try:
        import nvidia
    except ImportError:
        return
    for base in nvidia.__path__:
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

    def _run(self, model, audio):
        segments, _ = model.transcribe(audio, language="en", vad_filter=True)
        return " ".join(s.text.strip() for s in segments).strip()

    def warm_up(self) -> None:
        with self._lock:
            if self._model is not None:
                return
            _add_nvidia_dll_dirs()
            from faster_whisper import WhisperModel

            try:
                model = WhisperModel(self.model_size, device="cuda", compute_type="float16")
                # Construction can succeed while the first inference fails (missing DLLs).
                self._run(model, np.zeros(SAMPLE_RATE, dtype="float32"))
                self.device = "cuda"
            except Exception:
                model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
                self.device = "cpu"
            self._model = model

    def transcribe(self, audio: np.ndarray) -> str:
        self.warm_up()
        return self._run(self._model, audio)
