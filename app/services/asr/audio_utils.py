"""Audio preprocessing utilities for ASR."""
import io
import logging
from typing import Tuple, Optional
import numpy as np
from pydub import AudioSegment

logger = logging.getLogger(__name__)


def read_audio_file(
    audio_bytes: bytes,
    target_sr: int = 16000,
    max_duration: float = 18000
) -> np.ndarray:
    """
    OPTIMIZED: Read audio with size limit check
    
    Convert audio bytes (MP3) → numpy array chuẩn cho ASR.
    
    Steps:
    1. Quick size check before loading
    2. Load audio với Pydub (auto-detect format via FFmpeg)
    3. Check duration limit
    4. Convert to mono (if stereo)
    5. Resample to target_sr (16kHz)
    6. Convert to numpy float32
    7. Normalize to [-1, 1]
    
    Args:
        audio_bytes: Raw audio file bytes (MP3)
        target_sr: Target sample rate (default: 16000)
        max_duration: Maximum duration in seconds (default: 18000 = 5 hours)
    
    Returns:
        np.ndarray: Float32, mono, 16kHz, normalized [-1, 1]
    
    Raises:
        ValueError: If audio file is invalid or empty
    """
    try:
        # Quick size check before loading
        size_mb = len(audio_bytes) / (1024 * 1024)
        
        # Rough estimate: 1 minute mp3 ≈ 1MB, so 100MB ≈ 100min
        if size_mb > 100:
            logger.warning(f"Large file detected: {size_mb:.1f}MB - this may take time")
        
        # 1. Load audio (Pydub auto-detects format via FFmpeg)
        audio_seg = AudioSegment.from_file(io.BytesIO(audio_bytes))
        
        # Check if audio is empty
        if len(audio_seg) == 0:
            raise ValueError("Audio file is empty")
        
        # 2. Check duration limit
        duration = len(audio_seg) / 1000.0  # ms to seconds
        logger.info(f"Audio duration: {duration:.2f}s")
        
        if duration > max_duration:
            logger.warning(f"Audio duration ({duration:.2f}s) exceeds max ({max_duration}s), truncating...")
            audio_seg = audio_seg[:int(max_duration * 1000)]
        
        # 3. Convert to Mono (if stereo)
        if audio_seg.channels > 1:
            logger.info(f"Converting stereo ({audio_seg.channels} channels) to mono")
            audio_seg = audio_seg.set_channels(1)
        
        # 4. Resample to target sample rate
        if audio_seg.frame_rate != target_sr:
            logger.info(f"Resampling from {audio_seg.frame_rate}Hz to {target_sr}Hz")
            audio_seg = audio_seg.set_frame_rate(target_sr)
        
        # 5. Convert to numpy array (vectorized)
        samples = np.array(audio_seg.get_array_of_samples(), dtype=np.float32)
        
        # 6. Normalize based on sample width
        if audio_seg.sample_width == 2:  # 16-bit
            samples /= 32768.0
        elif audio_seg.sample_width == 4:  # 32-bit
            samples /= 2147483648.0
        else:
            samples /= float(2 ** (8 * audio_seg.sample_width - 1))
        
        logger.info(f"Audio preprocessing complete: shape={samples.shape}, dtype={samples.dtype}, "
                   f"min={samples.min():.4f}, max={samples.max():.4f}")
        
        return samples
        
    except Exception as e:
        logger.error(f"Error reading audio file: {str(e)}")
        raise ValueError(f"Failed to process audio file: {str(e)}") from e


def trim_silence(
    audio: np.ndarray,
    threshold_db: float = -40.0
) -> np.ndarray:
    """
    Trim leading/trailing silence (vectorized).
    
    Args:
        audio: Audio numpy array (float32, [-1, 1])
        threshold_db: Silence threshold in dB (default: -40.0)
    
    Returns:
        Trimmed audio array
    """
    threshold_linear = 10 ** (threshold_db / 20)
    
    mask = np.abs(audio) > threshold_linear
    
    if not mask.any():
        return np.array([], dtype=np.float32)
    
    start = np.argmax(mask)
    end = len(audio) - np.argmax(mask[::-1])
    
    return audio[start:end]


def calculate_audio_metrics(audio: np.ndarray, sr: int = 16000) -> dict:
    """
    Calculate audio metrics (vectorized).
    
    Args:
        audio: Audio numpy array (float32)
        sr: Sample rate (default: 16000)
    
    Returns:
        Dictionary with audio metrics
    """
    if len(audio) == 0:
        return {
            'duration': 0,
            'rms_db': -np.inf,
            'peak_db': -np.inf
        }

    # Vectorized calculations
    rms = np.sqrt(np.mean(audio ** 2))
    peak = np.max(np.abs(audio))
    
    return {
        'duration': len(audio) / sr,
        'sample_rate': sr,
        'samples': len(audio),
        'rms': float(rms),
        'rms_db': float(20 * np.log10(rms)) if rms > 0 else -float('inf'),
        'peak': float(peak),
        'peak_db': float(20 * np.log10(peak)) if peak > 0 else -float('inf'),
    }


def validate_audio_format(
    audio: np.ndarray,
    min_duration: float = 0.1,
    max_duration: float = 360000.0,
    sr: int = 16000
) -> Tuple[bool, Optional[str]]:
    """
    Validate audio format.
    
    Args:
        audio: Audio numpy array (float32)
        min_duration: Minimum duration in seconds (default: 0.1)
        max_duration: Maximum duration in seconds (default: 600.0 = 10 minutes)
        sr: Sample rate (default: 16000)
    
    Returns:
        Tuple of (is_valid, error_message)
    """
    if audio.size == 0:
        return False, "Empty audio"
    
    duration = len(audio) / sr
    
    if duration < min_duration:
        return False, f"Audio too short: {duration:.2f}s < {min_duration}s"
    
    if duration > max_duration:
        return False, f"Audio too long: {duration:.2f}s > {max_duration}s"
    
    if np.isnan(audio).any() or np.isinf(audio).any():
        return False, "Audio contains NaN or Inf"
    
    return True, None