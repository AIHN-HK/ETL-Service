"""Sherpa-ONNX model loader (Singleton pattern)."""
import os
import logging
from pathlib import Path
from typing import Optional
import sherpa_onnx

from app.core.config import settings

logger = logging.getLogger(__name__)

# Global state (Singleton pattern)
_offline_recognizer: Optional[sherpa_onnx.OfflineRecognizer] = None
_models_loaded = False


def get_sherpa_models() -> Optional[sherpa_onnx.OfflineRecognizer]:
    """
    Get Sherpa models - Singleton pattern
    Load only once, reuse everywhere
    
    Returns:
        OfflineRecognizer instance or None if failed
    """
    global _offline_recognizer, _models_loaded
    
    # Return cached instance if already loaded
    if _models_loaded:
        return _offline_recognizer
    
    # Load models (first time only)
    try:
        _offline_recognizer = _load_offline_model()
        _models_loaded = True
        logger.info("Sherpa models loaded successfully")
        return _offline_recognizer
    except Exception as e:
        logger.error(f"Failed to load models: {e}", exc_info=True)
        raise


def _load_offline_model() -> sherpa_onnx.OfflineRecognizer:
    """
    Load offline (batch) recognizer theo hướng dẫn sherpa-onnx
    
    Returns:
        OfflineRecognizer instance
    """
    # 1. Get model directory
    model_dir = Path(settings.BASE_DIR) / "model"
    logger.info(f"Loading offline model from {model_dir}")
    
    # 2. Define model file paths (dùng tên file thực tế trong model folder)
    encoder_file = model_dir / "encoder-epoch-20-avg-10.int8.onnx"
    decoder_file = model_dir / "decoder-epoch-20-avg-10.int8.onnx"
    joiner_file = model_dir / "joiner-epoch-20-avg-10.int8.onnx"
    tokens_file = model_dir / "config.json"  # config.json là tokens.txt đã rename
    
    # 3. Check all files exist
    required_files = {
        "encoder": encoder_file,
        "decoder": decoder_file,
        "joiner": joiner_file,
        "tokens": tokens_file
    }
    
    for name, file_path in required_files.items():
        if not file_path.exists():
            raise FileNotFoundError(f"Model file not found: {file_path}")
    
    logger.info("Model files found. Creating OfflineRecognizer...")
    logger.info(f"  Encoder: {encoder_file}")
    logger.info(f"  Decoder: {decoder_file}")
    logger.info(f"  Joiner: {joiner_file}")
    logger.info(f"  Tokens: {tokens_file}")
    
    # 4. Create recognizer với đúng parameters
    recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=str(encoder_file),
        decoder=str(decoder_file),
        joiner=str(joiner_file),
        tokens=str(tokens_file),
        num_threads=1,              
        sample_rate=16000,         
        feature_dim=80,             
        decoding_method="greedy_search",  
        provider="cpu",              
    )
    
    logger.info("Offline model loaded successfully")
    return recognizer