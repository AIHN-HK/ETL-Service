"""Ingestion service for processing documents into knowledge base."""
from datetime import datetime
from pathlib import Path
import uuid
from typing import Optional

from app.services.loaders import PDFLoader, AudioLoader, DocxLoader, VideoLoader
from app.services.processing import TextCleaner, Chunker, Deduplicator
from app.services.embedding import OpenAIEmbedder, Embedder
from app.database import MongoMetadataRepository, QdrantVectorRepository, MetadataRepository, VectorRepository
from app.schemas import IngestRequest, IngestResult
from app.schemas.vector_document import VectorDocument
from app.schemas.metadata_document import MetadataDocument
from app.core import exceptions
from app.core.config import settings
from app.core.logging import logger


class IngestionService:
    """Service for ingesting documents into the knowledge base."""
    
    def __init__(
        self,
        embedder: Optional[Embedder] = None,
        metadata_repo: Optional[MetadataRepository] = None,
        vector_repo: Optional[VectorRepository] = None
    ):
        # Loaders - support PDF, DOCX, Audio, Video (MP3/WAV/MP4)
        # Shared loader instances
        audio_loader = AudioLoader()
        video_loader = VideoLoader()
        
        self.loaders = {
            'pdf': PDFLoader(),
            'docx': DocxLoader(),
            'audio': audio_loader,
            'mp3': audio_loader,
            'wav': audio_loader,
            'video': video_loader,
            'mp4': video_loader,
        }
        
        self.cleaner = TextCleaner()
        self.chunker = Chunker()
        self.deduplicator = Deduplicator()
        
        self.embedder = embedder or OpenAIEmbedder()
        self.metadata_repo = metadata_repo or MongoMetadataRepository()
        self.vector_repo = vector_repo or QdrantVectorRepository()
        
        logger.info("Initialized IngestionService")

    async def ingest(self, request: IngestRequest) -> IngestResult:
        """
        Ingest a document into the knowledge base.
        Flow: Load -> Clean -> Chunk -> Deduplicate -> Embed -> Save to ES/Mongo
        """
        doc_id = str(uuid.uuid4())
        created_at = datetime.utcnow()
        
        try:
            logger.info(f"Starting ingestion for {request.type}: {request.source}")
            
            loader = self.loaders.get(request.type)
            if not loader:
                raise exceptions.LoaderError(f"No loader for type: {request.type}")
            
            source_path = Path(request.source)
            if not source_path.exists():
                raise exceptions.LoaderError(f"File not found: {request.source}")
            
            text = await loader.load(str(source_path))
            if not text or not text.strip():
                raise exceptions.LoaderError(f"No content extracted from: {request.source}")
            
            logger.debug(f"Loaded {len(text)} characters from {request.type}")
            
            cleaned = self.cleaner.clean(text)
            logger.debug(f"Cleaned text: {len(cleaned)} characters")
            
            chunks = self.chunker.chunk(cleaned)
            if not chunks:
                raise exceptions.ProcessingError("No chunks created from text")
            
            logger.debug(f"Created {len(chunks)} chunks")
            
            unique_chunks = self.deduplicator.deduplicate(chunks)
            logger.debug(f"After deduplication: {len(unique_chunks)} unique chunks")
            
            embeddings = await self.embedder.embed(unique_chunks)
            if len(embeddings) != len(unique_chunks):
                raise exceptions.EmbeddingError(
                    f"Embedding count mismatch: {len(embeddings)} != {len(unique_chunks)}"
                )
            
            logger.info(f"Generated {len(embeddings)} embeddings")
            
            chunk_ids = [str(uuid.uuid4()) for _ in unique_chunks]
            chunk_indices = list(range(len(unique_chunks)))
            
            await self.vector_repo.save_vectors(
                vectors=embeddings,
                chunk_ids=chunk_ids,
                texts=unique_chunks,
                doc_id=doc_id,
                source_type=request.type,
                chunk_indices=chunk_indices,
                title=request.title,
                source=request.source
            )
            
            metadata_doc = MetadataDocument(
                _id=doc_id,
                doc_id=doc_id,
                source=request.source,
                source_type=request.type,
                source_url=request.source_url,
                title=request.title,
                chunks_count=len(unique_chunks),
                embeddings_count=len(embeddings),
                status="completed",
                metadata=request.metadata or {},
                created_at=created_at,
                updated_at=created_at
            )
            
            await self.metadata_repo.save_metadata(metadata_doc)
            logger.info(f"Saved metadata to MongoDB for doc_id: {doc_id}")
            
            return IngestResult(
                status="success",
                chunks_count=len(unique_chunks),
                embeddings_count=len(embeddings),
                indexed_docs=1,
                document_id=doc_id,
                errors=[]
            )
            
        except exceptions.IngestionError as e:
            logger.error(f"Ingestion error: {str(e)}")
            return IngestResult(
                status="error",
                chunks_count=0,
                embeddings_count=0,
                indexed_docs=0,
                errors=[str(e)]
            )
        except Exception as e:
            logger.exception(f"Unexpected error during ingestion: {str(e)}")
            return IngestResult(
                status="error",
                chunks_count=0,
                embeddings_count=0,
                indexed_docs=0,
                errors=[f"Unexpected error: {str(e)}"]
            )

    async def ingest_faq(self, request: IngestRequest) -> IngestResult:
        """
        Ingest structured FAQ JSON document.
        Special handling: Mapped 1:1 items to chunks.
        """
        doc_id = str(uuid.uuid4())
        created_at = datetime.utcnow()
        
        try:
            logger.info(f"Starting FAQ ingestion: {request.source}")
            
            source_path = Path(request.source)
            if not source_path.exists():
                raise exceptions.LoaderError(f"File not found: {request.source}")
            
            # 1. Load JSON
            try:
                import json
                content = source_path.read_text(encoding="utf-8")
                data = json.loads(content)
            except Exception as e:
                raise exceptions.LoaderError(f"Invalid JSON file: {e}")

            if not isinstance(data, list):
                raise exceptions.LoaderError("FAQ root must be a list")

            # 2. Process Items (Chunking)
            unique_chunks = []
            chunk_metadatas = []
            
            for item in data:
                question = item.get("question", "").strip()
                answer = item.get("answer", "").strip()
                topic = item.get("topic", "General")
                
                if question and answer:
                    combined = f"Topic: {topic}\nQuestion: {question}\nAnswer: {answer}"
                    unique_chunks.append(combined)
                    chunk_metadatas.append(item)
            
            if not unique_chunks:
                raise exceptions.ProcessingError("No valid FAQ items found")
            
            logger.info(f"Loaded {len(unique_chunks)} FAQ items")

            # 3. Embed
            embeddings = await self.embedder.embed(unique_chunks)
            
            # 4. Save
            chunk_ids = [str(uuid.uuid4()) for _ in unique_chunks]
            chunk_indices = list(range(len(unique_chunks)))
            
            await self.vector_repo.save_vectors(
                vectors=embeddings,
                chunk_ids=chunk_ids,
                texts=unique_chunks,
                doc_id=doc_id,
                source_type="faq",
                chunk_indices=chunk_indices,
                title=request.title,
                source=request.source
            )
            
            metadata_doc = MetadataDocument(
                _id=doc_id,
                doc_id=doc_id,
                source=request.source,
                source_type="faq",
                source_url=request.source_url,
                title=request.title,
                chunks_count=len(unique_chunks),
                embeddings_count=len(embeddings),
                status="completed",
                metadata={"item_count": len(unique_chunks)},
                created_at=created_at,
                updated_at=created_at
            )
            
            await self.metadata_repo.save_metadata(metadata_doc)
            
            return IngestResult(
                status="success",
                chunks_count=len(unique_chunks),
                embeddings_count=len(embeddings),
                indexed_docs=1,
                document_id=doc_id,
                errors=[]
            )

        except Exception as e:
            logger.exception(f"FAQ Ingestion failed: {str(e)}")
            return IngestResult(
                status="error",
                chunks_count=0,
                embeddings_count=0,
                indexed_docs=0,
                errors=[str(e)]
            )
