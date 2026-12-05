# Third-party notices

Nudge is MIT-licensed (see [`LICENSE`](LICENSE)). The Windows downloads bundle the components below,
each under its own licence. The full licence texts are available from the linked projects; where a
package includes its licence file, the downloads keep it inside `_internal\`.

| Component | Version | Licence | Used for |
|---|---|---|---|
| [Python](https://www.python.org/) | 3.14 | PSF License | runtime |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | 1.2.1 | MIT | speech recognition |
| [CTranslate2](https://github.com/OpenNMT/CTranslate2) | 4.9.1 | MIT | speech model inference |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | 1.32 | MIT | voice-activity detection |
| [Silero VAD](https://github.com/snakers4/silero-vad) model | (via faster-whisper) | MIT | detecting speech in recordings |
| [tokenizers](https://github.com/huggingface/tokenizers) | 0.23 | Apache-2.0 | text tokenizer |
| [huggingface_hub](https://github.com/huggingface/huggingface_hub) | 2.5 | Apache-2.0 | downloading the speech model |
| [PyAV](https://github.com/PyAV-Org/PyAV) | 19.0 | BSD-3-Clause | audio decoding |
| [FFmpeg](https://ffmpeg.org/) libraries (bundled by PyAV) | — | LGPL-2.1-or-later | audio decoding |
| [pywebview](https://github.com/r0x0r/pywebview) | 6.2 | BSD-3-Clause | app windows |
| [pythonnet](https://github.com/pythonnet/pythonnet) / clr_loader | 3.2 / 0.3 | MIT | Windows Forms bridge |
| [pystray](https://github.com/moses-palmer/pystray) | 0.19.5 | LGPL-3.0 | tray icon |
| [Pillow](https://github.com/python-pillow/Pillow) | 13.0 | MIT-CMU (HPND) | tray icon image |
| [sounddevice](https://github.com/spatialaudio/python-sounddevice) + [PortAudio](http://www.portaudio.com/) | 0.5.6 | MIT | microphone recording |
| [NumPy](https://numpy.org/) | 2.5 | BSD-3-Clause | audio buffers |
| NVIDIA [cuBLAS](https://developer.nvidia.com/cublas) and [cuDNN](https://developer.nvidia.com/cudnn) (GPU download only) | CUDA 12 / cuDNN 9 | [NVIDIA Software License Agreement / CUDA EULA](https://docs.nvidia.com/cuda/eula/) (redistributable runtime) | speech recognition on NVIDIA graphics cards |

**Not bundled, used from your system or downloaded:**

- **Microsoft Edge WebView2 Runtime** (part of Windows 11; Microsoft's terms) displays the app's windows.
- **Whisper speech model** `Systran/faster-whisper-small`, a CTranslate2 conversion of OpenAI's
  Whisper *small* model (MIT License), is downloaded from Hugging Face on first use.

**LGPL components (FFmpeg, pystray):** they are used unmodified. Their source code is available from
the linked projects. You may replace them: build Nudge from source (see the README) with your own
version of the library.

If you think a notice is missing or wrong, please open an issue.
