"""Docx document loader using python-docx."""
from io import BytesIO
from pathlib import Path
from shutil import copyfileobj
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile
import docx
from app.services.loaders.base import Loader
from app.core.logging import logger
from app.core.config import settings
from app.core.exceptions import LoaderError


class DocxLoader(Loader):
    """Loader for Microsoft Word (.docx) documents."""

    async def load(self, source: str) -> str:
        """
        Load text content from a .docx file.
        
        Args:
            source: Path to .docx file
            
        Returns:
            Extracted text content
            
        Raises:
            LoaderError: If file not found or extraction fails
        """
        file_path = Path(source)
        
        if not file_path.exists():
            raise LoaderError(f"File not found: {file_path}")
        
        try:
            bounded_archive = BytesIO()
            with ZipFile(file_path) as archive, ZipFile(bounded_archive, "w") as normalized:
                entries = archive.infolist()
                if (len(entries) > settings.MAX_DOCX_ENTRIES or
                        sum(e.file_size for e in entries) > settings.MAX_DOCX_EXPANDED_MB * 1024**2):
                    raise LoaderError("DOCX expanded archive limit exceeded")
                # Repack into a bounded stored archive, so the parser never decompresses
                # entries in one unbounded read based on untrusted ZIP metadata.
                for entry in entries:
                    if entry.compress_type not in {ZIP_STORED, ZIP_DEFLATED}:
                        raise LoaderError("Unsupported DOCX compression method")
                    with archive.open(entry) as source, normalized.open(entry.filename, "w") as output:
                        copyfileobj(source, output, length=64 * 1024)
            bounded_archive.seek(0)
            doc = docx.Document(bounded_archive)
            texts = []
            chars = 0

            def append_text(text: str):
                nonlocal chars
                text = text.strip()
                if text:
                    chars += len(text) + (1 if texts else 0)
                    if chars > settings.MAX_DOCUMENT_CHARS:
                        raise LoaderError("DOCX text limit exceeded")
                    texts.append(text)
            
            for para in doc.paragraphs:
                append_text(para.text)
            
            # Also extract text from tables
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        for para in cell.paragraphs:
                            append_text(para.text)

            if not texts:
                raise LoaderError(f"No text extracted from DOCX: {file_path}")
            
            result = "\n".join(texts)
            logger.info(f"Extracted {len(texts)} paragraphs from DOCX: {file_path.name}")
            
            return result
            
        except Exception as e:
            raise LoaderError(f"Failed to load DOCX {file_path}: {str(e)}") from e
