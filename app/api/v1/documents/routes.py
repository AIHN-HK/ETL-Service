"""CMS document endpoints: upload, list, edit, publish, reprocess, delete, download, view chunks."""
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse

from app.api.deps import get_document_service
from app.schemas.document import DocStatus, DocumentPage, DocumentPatch
from app.services.documents import DocumentService

router = APIRouter()


@router.post("", status_code=202, summary="Tải tài liệu lên (xử lý chạy nền)")
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    category: str = Form(...),
    title: Optional[str] = Form(default=None),
    tags: Optional[str] = Form(default=None, description="Phân cách bằng dấu phẩy"),
    description: Optional[str] = Form(default=""),
    svc: DocumentService = Depends(get_document_service),
):
    doc = await svc.create_upload(filename=file.filename or "", stream=file, category=category,
                                  title=title, tags=tags, description=description or "")
    background_tasks.add_task(svc.process, doc.id)
    return doc.public()


@router.get("", response_model=DocumentPage, summary="Danh sách tài liệu")
async def list_documents(
    status: Optional[DocStatus] = None,
    category: Optional[str] = None,
    source_type: Optional[str] = None,
    q: Optional[str] = Query(default=None, max_length=200, description="Tìm theo tên"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    svc: DocumentService = Depends(get_document_service),
):
    items, total = await svc.list(status=status, category=category, source_type=source_type,
                                  q=q, page=page, size=size)
    return DocumentPage(items=[d.public() for d in items], total=total, page=page, size=size)


@router.get("/{doc_id}", summary="Chi tiết tài liệu")
async def get_document(doc_id: str, svc: DocumentService = Depends(get_document_service)):
    return (await svc.get(doc_id)).public()


@router.patch("/{doc_id}", summary="Sửa tên, mô tả, nhóm, tags")
async def update_document(doc_id: str, patch: DocumentPatch,
                          svc: DocumentService = Depends(get_document_service)):
    return (await svc.update_meta(doc_id, patch)).public()


@router.post("/{doc_id}/publish", summary="Đăng: agent bắt đầu dùng được")
async def publish_document(doc_id: str, svc: DocumentService = Depends(get_document_service)):
    return (await svc.publish(doc_id)).public()


@router.post("/{doc_id}/unpublish", summary="Gỡ: về nháp, agent không dùng nữa")
async def unpublish_document(doc_id: str, svc: DocumentService = Depends(get_document_service)):
    return (await svc.unpublish(doc_id)).public()


@router.post("/{doc_id}/reprocess", status_code=202, summary="Xử lý lại từ file gốc (xong về nháp)")
async def reprocess_document(doc_id: str, background_tasks: BackgroundTasks,
                             svc: DocumentService = Depends(get_document_service)):
    doc = await svc.start_reprocess(doc_id)
    background_tasks.add_task(svc.process, doc_id)
    return doc.public()


@router.delete("/{doc_id}", status_code=204, summary="Xóa tài liệu, các đoạn và file gốc")
async def delete_document(doc_id: str, svc: DocumentService = Depends(get_document_service)):
    await svc.delete(doc_id)


@router.get("/{doc_id}/file", summary="Tải file gốc")
async def download_file(doc_id: str, svc: DocumentService = Depends(get_document_service)):
    doc = await svc.get(doc_id)
    return FileResponse(svc.file_path(doc), filename=doc.file.name)


@router.get("/{doc_id}/chunks", summary="Xem các đoạn đã chia (chỉ đọc)")
async def list_chunks(
    doc_id: str,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    svc: DocumentService = Depends(get_document_service),
):
    return await svc.chunks(doc_id, offset=offset, limit=limit)
