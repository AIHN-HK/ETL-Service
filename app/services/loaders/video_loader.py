"""Video loader using ffmpeg and AudioLoader."""
import asyncio
from pathlib import Path
import tempfile
import os
import ffmpeg
from app.services.loaders.base import Loader
from app.services.loaders.audio_loader import AudioLoader
from app.core.logging import logger
from app.core.exceptions import LoaderError


class VideoLoader(Loader):
    """Loader for Video files (MP4, MKV, etc.) - extracts audio and transcribes it."""
    
    def __init__(self):
        self.audio_loader = AudioLoader()

    async def load(self, source: str) -> str:
        """
        Extract audio from video and transcribe it.
        
        Args:
            source: Path to video file
            
        Returns:
            Transcribed text content
        """
        video_path = Path(source)
        
        if not video_path.exists():
            raise LoaderError(f"Video file not found: {video_path}")
        
        # Create temp file for extracted audio
        fd, temp_audio_path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        
        try:
            logger.info(f"Extracting audio from video: {video_path.name}")
            
            # Extract audio (16kHz, mono, pcm_s16le) for best ASR compatibility
            stream = (
                ffmpeg
                .input(str(video_path))
                .output(temp_audio_path, ac=1, ar=16000, format='wav', loglevel="error")
                .overwrite_output()
            )
            await asyncio.to_thread(stream.run, capture_stdout=True, capture_stderr=True)
            
            # Transcribe extracted audio
            logger.info("Audio extraction complete. Starting transcription...")
            text = await self.audio_loader.load(temp_audio_path)
            
            return text
            
        except ffmpeg.Error as e:
            error_msg = e.stderr.decode() if e.stderr else str(e)
            logger.error(f"FFmpeg error: {error_msg}")
            raise LoaderError(f"Failed to extract audio from video: {error_msg}") from e
        except Exception as e:
            raise LoaderError(f"Failed to process video {video_path}: {str(e)}") from e
        finally:
            # Cleanup temp file
            if os.path.exists(temp_audio_path):
                os.remove(temp_audio_path)
