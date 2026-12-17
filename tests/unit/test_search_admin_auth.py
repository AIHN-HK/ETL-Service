import json

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import create_app
from tests.unit.conftest import upload

FAQ = [
    {"question": "Nên chọn ngành trước hay chọn trường trước?", "answer": "Chọn ngành trước, chọn trường sau.",
     "topic": "Chiến lược chọn trường"},
    {"question": "Lương ngành sư phạm có thấp không?", "answer": "Lương đến từ năng lực.", "topic": "Nghề"},
]


def _faq(client, publish=True):
    doc_id = upload(client, name="faq.json", content=json.dumps(FAQ, ensure_ascii=False), category="faq").json()["id"]
    if publish:
        client.post(f"/v1/documents/{doc_id}/publish")
    return doc_id


def test_search_returns_published_only_by_default(client):
    doc_id = _faq(client, publish=False)
    assert client.post("/v1/search", json={"query": "chọn ngành trước hay trường trước"}).json() == []

    hits = client.post("/v1/search", json={"query": "chọn ngành trước hay trường trước", "status": None}).json()
    assert hits and hits[0]["doc_id"] == doc_id

    client.post(f"/v1/documents/{doc_id}/publish")
    hits = client.post("/v1/search", json={"query": "chọn ngành trước hay trường trước", "top_k": 1}).json()
    assert len(hits) == 1
    assert "Chọn ngành trước" in hits[0]["content"]
    assert hits[0]["status"] == "published" and hits[0]["category"] == "faq"


def test_search_filters_by_category(client):
    _faq(client)
    assert client.post("/v1/search", json={"query": "chọn ngành", "category": "nghe"}).json() == []
    assert client.post("/v1/search", json={"query": "chọn ngành", "category": "sai"}).status_code == 422
    assert client.post("/v1/search", json={"query": "x", "top_k": 50}).status_code == 422


def test_categories_and_stats(client):
    cats = client.get("/v1/categories").json()
    assert [c["code"] for c in cats] == ["nghe", "nganh_truong", "ky_nang", "faq", "tu_van_mau", "khac"]

    _faq(client)
    upload(client, content="FAIL")
    s = client.get("/v1/stats").json()
    assert s["documents"] == 2
    assert s["chunks"] == 2
    assert s["by_status"] == {"published": 1, "failed": 1}
    assert s["by_category"] == {"faq": 1, "nghe": 1}


def test_health_is_open_and_reports_checks(client):
    r = client.get("/health", headers={"X-Internal-Key": ""})
    assert r.status_code == 200
    assert r.json() == {"status": "healthy", "mongo": True, "qdrant": True}


def test_health_503_when_store_down(env):
    async def down():
        return False
    env.vectors.ping = down
    with TestClient(create_app(lambda: env)) as c:
        r = c.get("/health")
        assert r.status_code == 503
        assert r.json()["qdrant"] is False


def test_internal_key_required(env):
    with TestClient(create_app(lambda: env)) as c:
        assert c.get("/v1/documents").status_code == 401
        assert c.get("/v1/documents", headers={"X-Internal-Key": "sai"}).status_code == 401
        assert c.get("/v1/documents", headers={"X-Internal-Key": settings.INTERNAL_API_KEY}).status_code == 200


def test_no_key_configured_open_in_dev_only(env, monkeypatch):
    monkeypatch.setattr(settings, "INTERNAL_API_KEY", "")
    with TestClient(create_app(lambda: env)) as c:
        monkeypatch.setattr(settings, "APP_ENV", "development")
        assert c.get("/v1/documents").status_code == 200
        monkeypatch.setattr(settings, "APP_ENV", "production")
        assert c.get("/v1/documents").status_code == 503


def test_legacy_ingest_processes_synchronously(client):
    r = client.post("/v1/ingest/", files={"file": ("faq.json", json.dumps(FAQ).encode())},
                    data={"type": "faq", "metadata": json.dumps({"category": "faq"})})
    body = r.json()
    assert body["status"] == "success" and body["chunks_count"] == 2
    doc = client.get(f"/v1/documents/{body['document_id']}").json()
    assert doc["status"] == "draft" and doc["category"] == "faq"

    r = client.post("/v1/ingest/", files={"file": ("hong.pdf", b"FAIL")}, data={"metadata": "khong phai json"})
    body = r.json()
    assert body["status"] == "error" and body["errors"]
    assert client.get(f"/v1/documents/{body['document_id']}").json()["category"] == "khac"
