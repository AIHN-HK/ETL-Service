"""Wrapper script to run ETL pipeline directly (without FastAPI)."""
import asyncio
import sys
from pathlib import Path
from typing import List, Optional

from app.core.config import settings
from app.core.logging import setup_logging, logger
from app.services.ingestion import IngestionService
from app.schemas import IngestRequest, IngestResult


async def ingest_file(
    service: IngestionService,
    file_path: Path,
    source_type: str,
    title: Optional[str] = None
) -> IngestResult:
    """
    Ingest a single file.
    
    Args:
        service: IngestionService instance
        file_path: Path to file
        source_type: 'pdf' or 'audio'
        title: Optional title for the document
    
    Returns:
        IngestResult
    """
    logger.info(f"\n{'='*60}")
    logger.info(f"Processing: {file_path.name}")
    logger.info(f"Type: {source_type}")
    logger.info(f"{'='*60}")
    
    request = IngestRequest(
        source=str(file_path),
        type=source_type,
        title=title or file_path.stem,
        metadata={
            "file_name": file_path.name,
            "file_size": file_path.stat().st_size
        }
    )
    
    result = await service.ingest(request)
    
    if result.status == "success":
        logger.info(f"Success: {result.chunks_count} chunks, {result.embeddings_count} embeddings")
    else:
        logger.error(f"Failed: {result.errors}")
    
    return result


async def ingest_folder(
    folder_path: Path,
    source_type: str,
    pattern: str = "*"
) -> List[IngestResult]:
    """
    Ingest all files in a folder.
    
    Args:
        folder_path: Path to folder
        source_type: 'pdf' or 'audio'
        pattern: File pattern (e.g., "*.pdf", "*.mp3")
    
    Returns:
        List of IngestResult
    """
    if not folder_path.exists():
        logger.error(f"Folder not found: {folder_path}")
        return []
    
    files = list(folder_path.glob(pattern))
    if not files:
        logger.warning(f"No files found in {folder_path} matching {pattern}")
        return []
    
    logger.info(f"Found {len(files)} files in {folder_path}")
    
    service = IngestionService()
    results = []
    
    # Use semaphore to limit concurrency
    concurrency_limit = settings.CONCURRENCY_LIMIT or 5
    semaphore = asyncio.Semaphore(concurrency_limit)
    
    async def process_file_safe(file_path):
        async with semaphore:
            try:
                return await ingest_file(service, file_path, source_type)
            except Exception as e:
                logger.error(f"Error processing {file_path.name}: {e}")
                return IngestResult(
                    status="error",
                    chunks_count=0,
                    embeddings_count=0,
                    indexed_docs=0,
                    errors=[str(e)]
                )
    
    # Process concurrent
    try:
        tasks = [process_file_safe(f) for f in files]
        results = await asyncio.gather(*tasks)
    finally:
        # Cleanup async clients to prevent resource leaks
        if hasattr(service, 'vector_repo') and hasattr(service.vector_repo, 'close'):
            await service.vector_repo.close()
        if hasattr(service, 'metadata_repo') and hasattr(service.metadata_repo, 'client'):
            service.metadata_repo.client.close()
    
    return results


async def main():
    """Main entry point."""
    setup_logging()
    
    logger.info("="*60)
    logger.info("ETL Pipeline - Direct Execution")
    logger.info("="*60)
    
    # Parse command line arguments
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python run_ingestion.py <file_path> [type]")
        print("  python run_ingestion.py --pdf")
        print("  python run_ingestion.py --audio")
        print("  python run_ingestion.py --all")
        sys.exit(1)
    
    arg = sys.argv[1]
    
    # Option 1: Process single file
    if Path(arg).exists():
        file_path = Path(arg)
        source_type = sys.argv[2] if len(sys.argv) > 2 else file_path.suffix[1:].lower()
        
        if source_type not in ['pdf', 'audio']:
            logger.error(f"Unsupported type: {source_type}. Use 'pdf' or 'audio'")
            sys.exit(1)
        
        service = IngestionService()
        result = await ingest_file(service, file_path, source_type)
        
        if result.status == "success":
            logger.info("\nIngestion completed successfully!")
            # cleanup
            if hasattr(service.vector_repo, "close"):
                await service.vector_repo.close()
            sys.exit(0)
        else:
            logger.error("\nIngestion failed!")
             # cleanup
            if hasattr(service.vector_repo, "close"):
                await service.vector_repo.close()
            sys.exit(1)
    
    # Option 2: Process all PDFs
    elif arg == "--pdf":
        pdf_folder = settings.DATA_DIR / "PDF"
        results = await ingest_folder(pdf_folder, "pdf", "*.pdf")
        
        success_count = sum(1 for r in results if r.status == "success")
        logger.info(f"\nSummary: {success_count}/{len(results)} PDFs processed successfully")
    
    # Option 3: Process all Audio files
    elif arg == "--audio":
        audio_folder = settings.DATA_DIR / "Audio"
        results = await ingest_folder(audio_folder, "audio", "*.mp3")
        
        success_count = sum(1 for r in results if r.status == "success")
        logger.info(f"\nSummary: {success_count}/{len(results)} audio files processed successfully")
    
    # Option 4: Process everything
    elif arg == "--all":
        logger.info("Processing all files (PDF + Audio)...")
        
        pdf_results = await ingest_folder(settings.DATA_DIR / "PDF", "pdf", "*.pdf")
        audio_results = await ingest_folder(settings.DATA_DIR / "Audio", "audio", "*.mp3")
        
        all_results = pdf_results + audio_results
        success_count = sum(1 for r in all_results if r.status == "success")
        
        logger.info(f"\nSummary: {success_count}/{len(all_results)} files processed successfully")
    
    else:
        logger.error(f"Unknown argument: {arg}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
