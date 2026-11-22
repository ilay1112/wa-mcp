"""Local speech-to-text for WhatsApp voice messages.

Uses faster-whisper (CTranslate2) so transcription runs entirely on this
machine -- no API key, no audio leaving the box. The model is downloaded from
Hugging Face on first use and cached under the usual HF cache dir.

Configuration (all optional, via environment variables):
  WHISPER_MODEL       Model size / name. Default "medium". Larger = more
                      accurate (esp. non-English like Hebrew) but slower and a
                      bigger download: tiny(~75MB) base(~145MB) small(~465MB)
                      medium(~1.5GB) large-v3(~3GB).
  WHISPER_DEVICE      "cpu" (default) or "cuda" if you have a supported GPU.
  WHISPER_COMPUTE     Compute type. Default "int8" on cpu, "float16" on cuda.
  WHISPER_LANGUAGE    Force a language code (e.g. "he", "en"). Default is
                      auto-detect.
"""

import os
from functools import lru_cache
from typing import Any


def _default_compute(device: str) -> str:
    if os.getenv("WHISPER_COMPUTE"):
        return os.environ["WHISPER_COMPUTE"]
    return "float16" if device == "cuda" else "int8"


@lru_cache(maxsize=2)
def _load_model(model_size: str, device: str, compute_type: str):
    # Imported lazily so merely importing this module (e.g. during tests or
    # when transcription is never used) does not pull in the heavy runtime.
    from faster_whisper import WhisperModel

    return WhisperModel(model_size, device=device, compute_type=compute_type)


def transcribe_audio_file(
    path: str,
    language: str | None = None,
    model_size: str | None = None,
) -> dict[str, Any]:
    """Transcribe an audio file to text using local Whisper.

    Args:
        path: Local path to the audio file (any ffmpeg-decodable format,
            including WhatsApp's Ogg/Opus voice notes).
        language: ISO code to force (e.g. "he", "en"). None = auto-detect
            (falls back to the WHISPER_LANGUAGE env var if set).
        model_size: Override the model for this call. None = WHISPER_MODEL env
            var or "small".

    Returns:
        dict with keys: text, language, language_probability, duration.

    Raises:
        FileNotFoundError: if the audio file does not exist.
        RuntimeError: if faster-whisper is not installed.
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Audio file not found: {path}")

    model_size = model_size or os.getenv("WHISPER_MODEL", "medium")
    device = os.getenv("WHISPER_DEVICE", "cpu")
    compute_type = _default_compute(device)
    language = language or os.getenv("WHISPER_LANGUAGE") or None

    try:
        model = _load_model(model_size, device, compute_type)
    except ImportError as e:
        raise RuntimeError(
            "faster-whisper is not installed. Run 'uv sync' in the "
            "whatsapp-mcp-server directory to install transcription support."
        ) from e

    # vad_filter trims silence/noise, which noticeably improves accuracy on
    # phone voice notes and skips dead air.
    segments, info = model.transcribe(path, language=language, vad_filter=True)

    text = "".join(segment.text for segment in segments).strip()

    return {
        "text": text,
        "language": info.language,
        "language_probability": round(float(info.language_probability), 3),
        "duration": round(float(info.duration), 2),
    }
