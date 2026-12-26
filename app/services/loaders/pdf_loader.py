"""PDF document loader using PyMuPDF (fitz)."""
from pathlib import Path
import fitz  # PyMuPDF
from app.services.loaders.base import Loader
from app.core.logging import logger
from app.core.config import settings
from app.core.exceptions import LoaderError


class PDFLoader(Loader):
    """Loader for PDF documents using PyMuPDF (fitz)."""
    
    async def load(self, source: str) -> str:
        """
        Load text content from a PDF file.
        
        Args:
            source: Path to PDF file
            
        Returns:
            Extracted text content
            
        Raises:
            LoaderError: If file not found or extraction fails
        """
        pdf_path = Path(source)
        
        if not pdf_path.exists():
            raise LoaderError(f"PDF file not found: {pdf_path}")
        
        doc = None
        try:
            doc = fitz.open(str(pdf_path))
            if doc.page_count > settings.MAX_PDF_PAGES:
                raise LoaderError("PDF page limit exceeded")
            texts = []
            chars = 0
            
            for page_num, page in enumerate(doc, 1):
                # "text": pure text, "blocks": text blocks
                # Using get_text("text") for general purpose
                page_text = page.get_text("text")
                if page_text and page_text.strip():
                    page_text = page_text.strip()
                    chars += len(page_text) + (2 if texts else 0)
                    if chars > settings.MAX_DOCUMENT_CHARS:
                        raise LoaderError("PDF text limit exceeded")
                    texts.append(page_text)
            
            if not texts:
                raise LoaderError(f"No text extracted from PDF: {pdf_path}")
            
            # Join pages with double newline
            result = "\n\n".join(texts)
            logger.info(f"Extracted {len(texts)} pages from PDF: {pdf_path.name}")
            
            return result
            
        except Exception as e:
            raise LoaderError(f"Failed to load PDF {pdf_path}: {str(e)}") from e
        finally:
            if doc is not None:
                doc.close()
