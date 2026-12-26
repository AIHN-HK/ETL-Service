"""Video loader using the same bounded media decoder as audio uploads."""
from app.services.loaders.base import Loader
from app.services.loaders.audio_loader import AudioLoader


class VideoLoader(Loader):
    """Extract and transcribe the first audio stream in a video file."""

    def __init__(self):
        self.audio_loader = AudioLoader()

    async def load(self, source: str) -> str:
        return await self.audio_loader.load(source)
