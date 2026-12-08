import shutil
import json
import os
import uuid
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Optional

from fastapi import APIRouter, HTTPException, UploadFile, File, Form, BackgroundTasks
from app.schemas import IngestRequest, IngestResult
from app.services.ingestion import IngestionService
from app.core.config import settings
from app.core.logging import logger

router = APIRouter()


@router.post("/", response_model=IngestResult)
async def ingest(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    type: str = Form(...),
    metadata: Optional[str] = Form(default="{}"),
):
    """
    Ingest a document via file upload.
    """
    service = IngestionService()
    
    # Create temp file
    file_ext = Path(file.filename).suffix
    temp_filename = f"upload_{uuid.uuid4()}{file_ext}"
    temp_path = settings.DATA_DIR / "uploads" / temp_filename
    
    # Ensure uploads dir exists
    temp_path.parent.mkdir(parents=True, exist_ok=True)
    
    try:
        # Save uploaded file
        with temp_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        logger.info(f"Saved upload to: {temp_path}")
        
        # Parse metadata
        try:
            metadata_dict = json.loads(metadata)
        except json.JSONDecodeError:
            metadata_dict = {}

        # Create request object
        request = IngestRequest(
            source=str(temp_path),
            type=type,
            metadata=metadata_dict,
            title=file.filename
        )
        
        # Process
        if type.lower() in ["faq", "json"]:
            result = await service.ingest_faq(request)
        else:
            result = await service.ingest(request)
        
        return result

    except Exception as e:
        logger.error(f"Error processing upload: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    
    finally:
        # Auto-delete temp file after processing (success or failure)
        if temp_path.exists():
            try:
                temp_path.unlink()
                logger.info(f"Deleted temp file: {temp_path}")
            except Exception as del_err:
                logger.warning(f"Failed to delete temp file {temp_path}: {del_err}")
