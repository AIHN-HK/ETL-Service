import json

from fastapi.testclient import TestClient

from app.main import create_app
from tests.unit.conftest import upload

LONG_TEXT = " ".join(f"Đoạn {i}: nghề lập trình viên cần tư duy logic và kiên nhẫn." for i in range(60))


# ---------------------------------------------------------------- upload + processing

def test_upload_processes_to_draft_and_keeps_file(client):
    r = upload(client, content=LONG_TEXT, title="Sổ tay IT", tags="it, lập trình, it")
    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "processing"  # response is sent before the background task runs
    assert "path" not in body["file"]
    doc_id = body["id"]

    doc = client.get(f"/v1/documents/{doc_id}").json()
    assert doc["status"] == "draft"
    assert doc["title"] == "Sổ tay IT"
    assert doc["tags"] == ["it", "lập trình"]
    assert doc["chunks_count"] > 1
    assert doc["source_type"] == "pdf"

    stored = client.svc.data_dir / "files" / f"{doc_id}.pdf"
    assert stored.read_text(encoding="utf-8") == LONG_TEXT
    payloads = client.svc.vectors.payloads(doc_id)
    assert len(payloads) == doc["chunks_count"]
    assert {p["status"] for p in payloads} == {"draft"}
    assert {p["category"] for p in payloads} == {"nghe"}
    assert payloads[0]["tags"] == ["it", "lập trình"]


def test_title_defaults_to_file_stem(client):
    doc_id = upload(client, name="Nghe Ke Toan.docx").json()["id"]
    doc = client.get(f"/v1/documents/{doc_id}").json()
    assert doc["title"] == "Nghe Ke Toan"
    assert doc["source_type"] == "docx"


def test_duplicate_file_is_rejected_with_existing_id(client):
    first = upload(client).json()["id"]
    r = upload(client, name="ten-khac.pdf")
    assert r.status_code == 409
    assert r.json()["existing_id"] == first
    assert len(list((client.svc.data_dir / "files").iterdir())) == 1


def test_invalid_category_and_extension(client):
    r = upload(client, category="lung_tung")
    assert r.status_code == 422
    assert "nghe" in r.json()["allowed"]
    r = upload(client, name="anh.png")
    assert r.status_code == 415
    assert client.get("/v1/documents").json()["total"] == 0


def test_too_large_and_empty_file(client):
    r = upload(client, content="x" * (1024 * 1024 + 1))
    assert r.status_code == 413
    r = upload(client, content="")
    assert r.status_code == 422
    files_dir = client.svc.data_dir / "files"
    assert not files_dir.exists() or not list(files_dir.iterdir())


def test_pipeline_error_ends_in_failed(client):
    doc_id = upload(client, content="FAIL file hỏng").json()["id"]
    doc = client.get(f"/v1/documents/{doc_id}").json()
    assert doc["status"] == "failed"
    assert "không đọc được" in doc["error"]
    assert client.svc.vectors.payloads(doc_id) == []


def test_faq_one_item_per_chunk(client):
    items = [
        {"question": "Chọn ngành trước hay trường trước?", "answer": "Chọn ngành trước.", "topic": "Chiến lược"},
        {"question": "Lương sư phạm thấp?", "answer": "Lương đến từ năng lực.", "topic": "Nghề"},
        {"question": "", "answer": "thiếu câu hỏi"},
    ]
    doc_id = upload(client, name="faq.json", content=json.dumps(items, ensure_ascii=False), category="faq").json()["id"]
    doc = client.get(f"/v1/documents/{doc_id}").json()
    assert doc["source_type"] == "faq"
    assert doc["chunks_count"] == 2
    chunks = client.get(f"/v1/documents/{doc_id}/chunks").json()
    assert chunks["total"] == 2
    assert chunks["items"][0]["content"].startswith("Topic: Chiến lược\nQuestion: Chọn ngành")


# ---------------------------------------------------------------- list / read

def test_list_filters_and_pagination(client):
    a = upload(client, name="a.pdf", content="nội dung a", title="Nghề bác sĩ").json()["id"]
    upload(client, name="b.pdf", content="nội dung b", title="Kỹ năng mềm", category="ky_nang")
    upload(client, name="c.pdf", content="FAIL", title="Hỏng")
    client.post(f"/v1/documents/{a}/publish")

    assert client.get("/v1/documents").json()["total"] == 3
    assert [d["id"] for d in client.get("/v1/documents?status=published").json()["items"]] == [a]
    assert client.get("/v1/documents?category=ky_nang").json()["total"] == 1
    assert client.get("/v1/documents?status=failed").json()["items"][0]["title"] == "Hỏng"
    assert client.get("/v1/documents?q=bác").json()["items"][0]["id"] == a
    page = client.get("/v1/documents?page=2&size=2").json()
    assert page["total"] == 3 and len(page["items"]) == 1


def test_unknown_document_is_404(client):
    assert client.get("/v1/documents/khong-co").status_code == 404
    assert client.post("/v1/documents/khong-co/publish").status_code == 404
    assert client.delete("/v1/documents/khong-co").status_code == 404


def test_download_original_file(client):
    doc_id = upload(client, name="So tay.pdf", content="nội dung gốc").json()["id"]
    r = client.get(f"/v1/documents/{doc_id}/file")
    assert r.status_code == 200
    assert r.content == "nội dung gốc".encode("utf-8")
    assert "So%20tay.pdf" in r.headers["content-disposition"]


def test_chunks_pagination(client):
    doc_id = upload(client, content=LONG_TEXT).json()["id"]
    total = client.get(f"/v1/documents/{doc_id}").json()["chunks_count"]
    page = client.get(f"/v1/documents/{doc_id}/chunks?offset=1&limit=1").json()
    assert page["total"] == total
    assert [c["chunk_index"] for c in page["items"]] == [1]


# ---------------------------------------------------------------- publish / edit / reprocess / delete

def test_publish_unpublish_sync_qdrant(client):
    doc_id = upload(client).json()["id"]
    r = client.post(f"/v1/documents/{doc_id}/publish")
    assert r.status_code == 200 and r.json()["status"] == "published"
    assert {p["status"] for p in client.svc.vectors.payloads(doc_id)} == {"published"}

    assert client.post(f"/v1/documents/{doc_id}/publish").status_code == 409
    r = client.post(f"/v1/documents/{doc_id}/unpublish")
    assert r.json()["status"] == "draft"
    assert {p["status"] for p in client.svc.vectors.payloads(doc_id)} == {"draft"}
    assert client.post(f"/v1/documents/{doc_id}/unpublish").status_code == 409


def test_cannot_publish_failed(client):
    doc_id = upload(client, content="FAIL").json()["id"]
    r = client.post(f"/v1/documents/{doc_id}/publish")
    assert r.status_code == 409
    assert r.json()["status"] == "failed"


def test_patch_syncs_payload(client):
    doc_id = upload(client).json()["id"]
    r = client.patch(f"/v1/documents/{doc_id}",
                     json={"title": "Tên mới", "category": "nganh_truong", "tags": ["tuyển sinh"],
                           "description": "mô tả"})
    assert r.status_code == 200
    assert r.json()["category"] == "nganh_truong"
    for p in client.svc.vectors.payloads(doc_id):
        assert (p["title"], p["category"], p["tags"]) == ("Tên mới", "nganh_truong", ["tuyển sinh"])
    assert client.patch(f"/v1/documents/{doc_id}", json={"category": "sai"}).status_code == 422
    assert client.patch(f"/v1/documents/{doc_id}", json={"title": "   "}).status_code == 422


def test_reprocess_replaces_chunks_and_returns_to_draft(client):
    doc_id = upload(client, content=LONG_TEXT).json()["id"]
    client.post(f"/v1/documents/{doc_id}/publish")
    before = {p["chunk_id"] for p in client.svc.vectors.payloads(doc_id)}

    r = client.post(f"/v1/documents/{doc_id}/reprocess")
    assert r.status_code == 202 and r.json()["status"] == "processing"

    doc = client.get(f"/v1/documents/{doc_id}").json()
    assert doc["status"] == "draft"
    after = client.svc.vectors.payloads(doc_id)
    assert len(after) == doc["chunks_count"] == len(before)
    assert not before & {p["chunk_id"] for p in after}
    assert {p["status"] for p in after} == {"draft"}


def test_reprocess_failed_document(client):
    doc_id = upload(client, content="FAIL").json()["id"]
    path = client.svc.data_dir / "files" / f"{doc_id}.pdf"
    path.write_text("giờ thì đọc được", encoding="utf-8")
    client.post(f"/v1/documents/{doc_id}/reprocess")
    doc = client.get(f"/v1/documents/{doc_id}").json()
    assert doc["status"] == "draft" and doc["error"] is None


def test_delete_removes_everything(client):
    doc_id = upload(client).json()["id"]
    assert client.delete(f"/v1/documents/{doc_id}").status_code == 204
    assert client.get(f"/v1/documents/{doc_id}").status_code == 404
    assert client.svc.vectors.payloads(doc_id) == []
    assert not (client.svc.data_dir / "files" / f"{doc_id}.pdf").exists()


async def test_processing_document_cannot_be_deleted_or_reprocessed(env):
    doc = await env.create_upload(filename="x.pdf", stream=_Bytes(b"abc"), category="nghe")
    app = create_app(lambda: env)
    with TestClient(app, headers={"X-Internal-Key": "test-internal-key"}) as c:
        # startup marks it failed (stale), so put it back to processing to simulate a running job
        await env.docs.update(doc.id, {"status": "processing"})
        assert c.delete(f"/v1/documents/{doc.id}").status_code == 409
        assert c.post(f"/v1/documents/{doc.id}/reprocess").status_code == 409


async def test_startup_fails_stale_processing(env):
    from datetime import timedelta
    from app.schemas.document import utcnow

    doc = await env.create_upload(filename="x.pdf", stream=_Bytes(b"abc"), category="nghe")
    recent = await env.create_upload(filename="fresh.pdf", stream=_Bytes(b"fresh"), category="nghe")
    env.docs.rows[doc.id].updated_at = utcnow() - timedelta(minutes=31)
    app = create_app(lambda: env)
    with TestClient(app, headers={"X-Internal-Key": "test-internal-key"}) as c:
        got = c.get(f"/v1/documents/{doc.id}").json()
        assert got["status"] == "failed"
        assert "khởi động lại" in got["error"]
        assert c.get(f"/v1/documents/{recent.id}").json()["status"] == "processing"


class _Bytes:
    def __init__(self, data):
        self.data = data

    def read(self, n):
        out, self.data = self.data[:n], self.data[n:]
        return out


def test_text_file_uses_real_text_loader(client):
    content = "\ufeffKịch bản tư vấn\n\n00:00 — Em muốn làm bác sĩ.\n" + LONG_TEXT
    doc_id = upload(client, name="transcript.txt", content=content, category="tu_van_mau").json()["id"]
    doc = client.get(f"/v1/documents/{doc_id}").json()
    assert doc["source_type"] == "text" and doc["status"] == "draft"
    first = client.get(f"/v1/documents/{doc_id}/chunks?limit=1").json()["items"][0]["content"]
    assert first.startswith("Kịch bản tư vấn 00:00")  # BOM dropped, whitespace normalised by the cleaner

    bad = upload(client, name="latin1.md", content="", category="khac")
    assert bad.status_code == 422  # empty file
