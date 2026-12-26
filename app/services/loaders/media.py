"""Bounded local-file audio decode shared by audio and video ingestion."""
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from app.core.config import settings
from app.core.exceptions import LoaderError

SAMPLE_RATE = 16_000
SAMPLE_BYTES = 2


def decode_media(source: Path) -> np.ndarray:
    """Reject oversized media before ASR; never decode entire input unbounded."""
    # Explicit local demuxers reject disguised playlists/concat inputs that could
    # reference unrelated files. These are the upload formats accepted by the CMS.
    input_format = {".mp3": "mp3", ".wav": "wav", ".m4a": "mov", ".mp4": "mov"}.get(source.suffix.lower())
    if input_format is None:
        raise LoaderError("Unsupported media container")
    max_seconds = settings.MAX_MEDIA_DURATION_SECONDS
    max_bytes = max_seconds * SAMPLE_RATE * SAMPLE_BYTES
    try:
        if source.stat().st_size > settings.MAX_UPLOAD_MB * 1024**2:
            raise LoaderError("Media input size limit exceeded")
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe", "-show_entries",
             "format=duration", "-of", "default=noprint_wrappers=1:nokey=1",
             "-f", input_format, str(source)],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            check=True, timeout=settings.MEDIA_TIMEOUT_SECONDS,
        )
        duration = float(probe.stdout.strip())
        if not math.isfinite(duration) or duration <= 0 or duration > max_seconds:
            raise LoaderError("Media duration limit exceeded or unavailable")
        # Bound actual decoded output even if container duration metadata lies.
        # Decode one extra second to detect over-budget media instead of silently truncating.
        with TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "audio.pcm"
            subprocess.run(
                ["ffmpeg", "-nostdin", "-xerror", "-v", "error", "-protocol_whitelist", "file,pipe",
                 "-f", input_format, "-i", str(source), "-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE),
                 "-t", str(max_seconds + 1), "-fs", str(max_bytes + SAMPLE_RATE * SAMPLE_BYTES),
                 "-f", "s16le", str(output)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                check=True, timeout=settings.MEDIA_TIMEOUT_SECONDS,
            )
            if output.stat().st_size > max_bytes:
                raise LoaderError("Decoded media size limit exceeded")
            return np.fromfile(output, dtype="<i2").astype(np.float32) / 32768.0
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        raise LoaderError("Cannot decode media within resource limits") from exc
