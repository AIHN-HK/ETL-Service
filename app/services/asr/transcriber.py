"""Core transcription logic using Sherpa-ONNX with VAD."""
import logging
import numpy as np
import sherpa_onnx
from typing import Optional, List
from functools import lru_cache

from app.services.asr.vad import VADSegmenter

logger = logging.getLogger(__name__)

SAMPLE_RATE = 16000

@lru_cache(maxsize=1)
def get_vad_segmenter() -> Optional[VADSegmenter]:
    """Lazy load VAD segmenter as a singleton."""
    try:
        return VADSegmenter()
    except FileNotFoundError:
        logger.warning("VAD model not found. Proceeding without VAD.")
        return None
    except Exception as e:
        logger.error(f"Failed to initialize VAD: {e}")
        return None

def transcribe_audio(
    model: sherpa_onnx.OfflineRecognizer,
    samples: np.ndarray,
    segment_seconds: float = 30.0,
    segment_overlap_seconds: float = 1.0,
) -> str:
    """
    Transcribe audio samples to text using VAD for segmentation.
    
    Args:
        model: OfflineRecognizer instance
        samples: numpy array (float32, 16kHz, mono)
    """
    # 1. Validation
    if len(samples) == 0:
        logger.warning("Empty audio samples provided")
        return ""
    
    if not isinstance(samples, np.ndarray):
        raise ValueError(f"Expected numpy array, got {type(samples)}")
    
    if samples.dtype != np.float32:
        samples = samples.astype(np.float32)
    
    # 2. VAD Segmentation
    vad = get_vad_segmenter()
    speech_segments = []
    
    if vad:
        try:
            logger.info("Detecting speech segments using Silero VAD...")
            speech_segments = vad.get_speech_timestamps(samples, sample_rate=SAMPLE_RATE)
            logger.info(f"Detected {len(speech_segments)} speech segments")
        except Exception as e:
            logger.error(f"VAD failed: {e}. Falling back to fixed chunks.")

    # 3. Transcription
    texts: List[str] = []
    
    if speech_segments:
        # VAD-based processing
        for seg in speech_segments:
            start, end = seg['start'], seg['end']
            segment_audio = samples[start:end]
            
            # Skip micro-segments (< 100 samples ~ 6ms)
            if len(segment_audio) < 100: 
                continue

            _transcribe_segment(model, segment_audio, texts)
    else:
        # Fallback: Fixed windows
        logger.warning(f"Using fallback fixed-window segmentation ({segment_seconds}s).")
        _process_chunks_fallback(model, samples, texts, segment_seconds, segment_overlap_seconds)

    result_text = " ".join(texts).strip()
    logger.info(f"Transcribed audio: {len(result_text)} chars")
    return result_text


def _transcribe_segment(model: sherpa_onnx.OfflineRecognizer, segment: np.ndarray, texts_list: List[str]):
    """Helper to transcribe a single audio segment."""
    stream = model.create_stream()
    stream.accept_waveform(SAMPLE_RATE, segment)
    model.decode_stream(stream)
    
    text = stream.result.text.strip()
    if text:
        texts_list.append(text)

def _process_chunks_fallback(
    model: sherpa_onnx.OfflineRecognizer, 
    samples: np.ndarray, 
    texts_list: List[str],
    segment_seconds: float,
    overlap_seconds: float
):
    """Fallback processing using fixed time windows."""
    seg_len = int(segment_seconds * SAMPLE_RATE)
    overlap = int(overlap_seconds * SAMPLE_RATE)
    
    # Validation
    if seg_len <= 0: seg_len = 30 * SAMPLE_RATE
    if overlap >= seg_len: overlap = 0
        
    total_len = len(samples)
    start = 0
    
    while start < total_len:
        end = min(start + seg_len, total_len)
        segment = samples[start:end]
        
        _transcribe_segment(model, segment, texts_list)

        if end == total_len:
            break
        start = end - overlap if overlap > 0 else end
