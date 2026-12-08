"""Test script for audio preprocessing - test từ A-Z với 1 audio file."""
import time
import logging
import sys
import io
from pathlib import Path

import numpy as np
from pydub import AudioSegment

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# Import config
from app.core.config import settings

# Setup basic logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def read_audio_file(
    audio_bytes: bytes,
    target_sr: int = 16000,
    max_duration: float = 18000
) -> np.ndarray:
    """
    Convert audio bytes (MP3) → numpy array chuẩn cho ASR.
    """
    try:
        # 1. Load audio (Pydub - use from_mp3 method)
        audio_seg = AudioSegment.from_mp3(io.BytesIO(audio_bytes))
        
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
        
        # 5. Convert to numpy array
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


def test_audio_preprocessing():
    """Test audio preprocessing với 1 file MP3 từ data/Audio/"""
    
    # Chọn 1 file audio để test
    audio_file = settings.DATA_DIR / "Audio" / "TV_01_BS.mp3"
    
    if not audio_file.exists():
        logger.error(f"Audio file not found: {audio_file}")
        return
    
    logger.info("=" * 60)
    logger.info("TEST AUDIO PREPROCESSING")
    logger.info("=" * 60)
    logger.info(f"Audio file: {audio_file}")
    logger.info(f"File size: {audio_file.stat().st_size / 1024 / 1024:.2f} MB")
    logger.warning("\n⚠️  NOTE: Pydub requires ffmpeg to process MP3 files.")
    logger.warning("   If ffmpeg is not installed, this test will fail.")
    logger.warning("   Install ffmpeg: https://ffmpeg.org/download.html\n")
    
    # Đo thời gian load
    start_time = time.time()
    
    try:
        # Đọc file audio thành bytes
        logger.info("\n[Step 1] Reading audio file...")
        read_start = time.time()
        with open(audio_file, "rb") as f:
            audio_bytes = f.read()
        read_time = time.time() - read_start
        logger.info(f"✓ File read complete in {read_time:.3f}s")
        
        # Preprocess audio
        logger.info("\n[Step 2] Preprocessing audio (convert to numpy array)...")
        logger.info("   (This requires ffmpeg to be installed)")
        preprocess_start = time.time()
        samples = read_audio_file(audio_bytes)
        preprocess_time = time.time() - preprocess_start
        logger.info(f"✓ Preprocessing complete in {preprocess_time:.3f}s")
        
        # Tính tổng thời gian
        total_time = time.time() - start_time
        
        # Kết quả
        logger.info("\n" + "=" * 60)
        logger.info("RESULTS")
        logger.info("=" * 60)
        logger.info(f"Audio shape: {samples.shape}")
        logger.info(f"Audio dtype: {samples.dtype}")
        logger.info(f"Audio min value: {samples.min():.4f}")
        logger.info(f"Audio max value: {samples.max():.4f}")
        logger.info(f"Audio duration: {len(samples) / 16000:.2f}s")
        logger.info(f"\n⏱️  Timing:")
        logger.info(f"  - File read: {read_time:.3f}s")
        logger.info(f"  - Preprocessing: {preprocess_time:.3f}s")
        logger.info(f"  - Total time: {total_time:.3f}s")
        logger.info("=" * 60)
        logger.info("✅ Test completed successfully!")
        
    except Exception as e:
        logger.error(f"❌ Test failed: {str(e)}", exc_info=True)
        raise


if __name__ == "__main__":
    test_audio_preprocessing()
