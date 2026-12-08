"""Docx document loader using python-docx."""
from pathlib import Path
import docx
from app.services.loaders.base import Loader
from app.core.logging import logger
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
            doc = docx.Document(str(file_path))
            texts = []
            
            for para in doc.paragraphs:
                if para.text and para.text.strip():
                    texts.append(para.text.strip())
            
            # Also extract text from tables
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        for para in cell.paragraphs:
                             if para.text and para.text.strip():
                                texts.append(para.text.strip())

            if not texts:
                raise LoaderError(f"No text extracted from DOCX: {file_path}")
            
            result = "\n".join(texts)
            logger.info(f"Extracted {len(texts)} paragraphs from DOCX: {file_path.name}")
            
            return result
            
        except Exception as e:
            raise LoaderError(f"Failed to load DOCX {file_path}: {str(e)}") from e
