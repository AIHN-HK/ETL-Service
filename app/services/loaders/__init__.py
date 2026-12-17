from app.services.loaders.base import Loader
from app.services.loaders.pdf_loader import PDFLoader
from app.services.loaders.audio_loader import AudioLoader
from app.services.loaders.docx_loader import DocxLoader
from app.services.loaders.video_loader import VideoLoader
from app.services.loaders.text_loader import TextLoader

__all__ = [
    "Loader",
    "PDFLoader",
    "AudioLoader",
    "DocxLoader",
    "VideoLoader",
    "TextLoader",
]
