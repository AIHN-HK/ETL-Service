"""Audio file loader using Sherpa-ONNX ASR."""
import asyncio
from pathlib import Path
from app.services.loaders.base import Loader
from app.core.logging import logger
from app.core.exceptions import LoaderError
from app.core.config import settings
from app.services.loaders.media import decode_media
from app.services.asr import (
    get_sherpa_models,
    transcribe_audio,
    validate_audio_format
)


class AudioLoader(Loader):
    """Loader for audio files - transcribes speech to text using Sherpa-ONNX."""
    
    def __init__(self):
        """Initialize AudioLoader and load ASR model."""
        self.model = None
        logger.info("Initializing AudioLoader with Sherpa-ONNX")
    
    def _ensure_model_loaded(self):
        """Lazy load model on first use."""
        if self.model is None:
            try:
                self.model = get_sherpa_models()
                logger.info("ASR model loaded successfully")
            except Exception as e:
                logger.error(f"Failed to load ASR model: {e}")
                raise LoaderError(f"ASR model not available: {e}") from e
    
    async def load(self, source: str) -> str:
        """
        Load and transcribe audio file.
        
        Args:
            source: Path to audio file (MP3, WAV, M4A, etc.)
            
        Returns:
            Transcribed text content
            
        Raises:
            LoaderError: If file not found or transcription fails
        """
        audio_path = Path(source)
        
        if not audio_path.exists():
            raise LoaderError(f"Audio file not found: {audio_path}")
        
        try:
            logger.info(f"Loading audio file: {audio_path.name}")
            samples = await asyncio.to_thread(decode_media, audio_path)

            # 3. Validate audio format
            is_valid, error_msg = validate_audio_format(samples, max_duration=settings.MAX_MEDIA_DURATION_SECONDS)
            if not is_valid:
                raise LoaderError(f"Invalid audio format: {error_msg}")
            
            # 4. Ensure model is loaded
            await asyncio.to_thread(self._ensure_model_loaded)
            
            # 5. Transcribe audio
            logger.info("Transcribing audio with Sherpa-ONNX...")
            text = await asyncio.to_thread(transcribe_audio, self.model, samples)
            
            if not text or not text.strip():
                logger.warning(f"No text transcribed from audio: {audio_path.name}")
                return ""
            
            if len(text) > settings.MAX_DOCUMENT_CHARS:
                raise LoaderError("Transcription character limit exceeded")
            logger.info(f"Transcribed {len(text)} characters from audio: {audio_path.name}")
            
            # 6. AI Punctuation Restoration
            try:
                from app.services.asr.punctuation import PunctuationRestorer
                logger.info("Restoring punctuation using OpenAI GPT...")
                # Initialize restorer (lazy load)
                restorer = PunctuationRestorer()
                restored_text = await restorer.restore(text)
                
                if restored_text:
                    if len(restored_text) > settings.MAX_DOCUMENT_CHARS:
                        raise LoaderError("Restored transcription character limit exceeded")
                    logger.info("Punctuation restoration completed.")
                    return restored_text.strip()
                else:
                    logger.warning("Punctuation restoration returned empty, using raw text.")
                    return text.strip()
                    
            except LoaderError:
                raise
            except Exception as p_err:
                logger.error(f"Punctuation restoration failed: {p_err}. Returning raw text.")
                return text.strip()
            
        except LoaderError:
            raise
        except Exception as e:
            logger.error(f"Failed to load audio {audio_path}: {str(e)}")
            raise LoaderError(f"Failed to transcribe audio {audio_path}: {str(e)}") from e
