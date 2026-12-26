"""Failure injection with fake repositories, no external services."""
import asyncio
from io import BytesIO
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.core.exceptions import DuplicateDocumentError, InvalidInputError
from app.database.mongodb import MongoDocumentRepository
from app.schemas.document import utcnow


async def create(env, text=b"sample", name="safe.txt"):
    return await env.create_upload(filename=name, stream=BytesIO(text), category="nghe")


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [DuplicateDocumentError("existing"), RuntimeError("rejected")])
async def test_upload_insert_failure_removes_only_its_file(env, monkeypatch, error):
    original = await create(env)
    monkeypatch.setattr(env.docs, "insert", AsyncMock(side_effect=error))
    with pytest.raises(type(error)):
        await create(env, b"new content")
    assert list(env.files_dir.iterdir()) == [env.file_path(original)]


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [RuntimeError("connection interrupted"), TimeoutError(), asyncio.CancelledError()])
async def test_upload_commit_then_error_retains_original(env, monkeypatch, error):
    insert = env.docs.insert

    async def insert_then_fail(doc):
        await insert(doc)
        raise error

    monkeypatch.setattr(env.docs, "insert", insert_then_fail)
    with pytest.raises(type(error)):
        await create(env)
    [doc] = env.docs.rows.values()
    assert env.file_path(doc).read_bytes() == b"sample"
    assert list(env.files_dir.iterdir()) == [env.file_path(doc)]


@pytest.mark.asyncio
async def test_upload_unknown_insert_and_read_retains_original(env, monkeypatch):
    monkeypatch.setattr(env.docs, "insert", AsyncMock(side_effect=RuntimeError("unknown write")))
    monkeypatch.setattr(env.docs, "get", AsyncMock(side_effect=RuntimeError("unavailable read")))
    with pytest.raises(RuntimeError, match="unknown write"):
        await create(env)
    [path] = env.files_dir.iterdir()
    assert path.suffix == ".txt" and path.read_bytes() == b"sample"


@pytest.mark.asyncio
async def test_orphan_scan_ignores_unsafe_and_inflight_entries(env, monkeypatch):
    assert await env.find_orphan_files() == []
    doc = await create(env)
    orphan, inflight, linked, directory = [env.files_dir / f"{uuid4()}.txt" for _ in range(4)]
    orphan.write_bytes(b"orphan")
    inflight.write_bytes(b"pending")
    inflight.with_suffix(".txt.part").write_bytes(b"pending")
    linked.symlink_to(orphan)
    directory.mkdir()
    (env.files_dir / "notes.txt").write_bytes(b"ignored")
    before = {p.name for p in env.files_dir.iterdir()}
    get = AsyncMock(wraps=env.docs.get)
    monkeypatch.setattr(env.docs, "get", get)
    assert await env.find_orphan_files() == [orphan.name]
    assert {call.args[0] for call in get.await_args_list} == {orphan.stem, doc.id}
    assert {p.name for p in env.files_dir.iterdir()} == before
    assert orphan.read_bytes() == b"orphan"


@pytest.mark.asyncio
async def test_orphan_scan_stops_at_limit(env, monkeypatch):
    env.files_dir.mkdir()
    for _ in range(3):
        (env.files_dir / f"{uuid4()}.txt").touch()
    get = AsyncMock(return_value=None)
    monkeypatch.setattr(env.docs, "get", get)
    assert await env.find_orphan_files(limit=0) == []
    assert len(await env.find_orphan_files(limit=1)) == 1
    get.assert_awaited_once()


@pytest.mark.asyncio
async def test_orphan_scan_caps_entries_even_without_matches(env, monkeypatch):
    from app.services.documents import document_service

    env.files_dir.mkdir()
    for _ in range(3):
        (env.files_dir / f"{uuid4()}.txt").touch()
    get = AsyncMock(return_value=object())
    monkeypatch.setattr(env.docs, "get", get)
    monkeypatch.setattr(document_service, "_ORPHAN_SCAN_MAX", 2)
    assert await env.find_orphan_files() == []
    assert get.await_count == 2


@pytest.mark.asyncio
async def test_orphan_scan_does_not_follow_replaced_files_directory(env):
    other = env.data_dir / "other"
    other.mkdir()
    env.files_dir.symlink_to(other, target_is_directory=True)
    with pytest.raises(InvalidInputError):
        await env.find_orphan_files()


@pytest.mark.asyncio
async def test_publish_cas_fails_before_vector_publish(env, monkeypatch):
    doc = await create(env)
    await env.process(doc.id)
    monkeypatch.setattr(env.docs, "update", AsyncMock(side_effect=RuntimeError("mongo offline")))
    with pytest.raises(RuntimeError):
        await env.publish(doc.id)
    assert (await env.get(doc.id)).status == "draft"
    assert {p["status"] for p in env.vectors.payloads(doc.id)} == {"draft"}


@pytest.mark.asyncio
async def test_partial_publish_is_hidden_then_rolled_back(env, monkeypatch):
    doc = await create(env)
    await env.process(doc.id)
    real = env.vectors.set_payload_by_doc

    async def fail_publish(doc_id, payload):
        await real(doc_id, payload)
        if payload["status"] == "published":
            assert (await env.get(doc_id)).status == "published"
            raise RuntimeError("uncertain vector write")

    monkeypatch.setattr(env.vectors, "set_payload_by_doc", fail_publish)
    with pytest.raises(RuntimeError):
        await env.publish(doc.id)
    assert (await env.get(doc.id)).status == "draft"
    assert {p["status"] for p in env.vectors.payloads(doc.id)} == {"draft"}


@pytest.mark.asyncio
async def test_failed_reprocess_restores_published(env, monkeypatch):
    doc = await create(env)
    await env.process(doc.id)
    await env.publish(doc.id)
    monkeypatch.setattr(env.docs, "update", AsyncMock(side_effect=RuntimeError("mongo offline")))
    with pytest.raises(RuntimeError):
        await env.start_reprocess(doc.id)
    assert (await env.get(doc.id)).status == "published"
    assert {p["status"] for p in env.vectors.payloads(doc.id)} == {"published"}


@pytest.mark.asyncio
async def test_failed_delete_retains_reprocessable_file(env, monkeypatch):
    doc = await create(env)
    await env.process(doc.id)
    await env.publish(doc.id)
    monkeypatch.setattr(env.docs, "delete", AsyncMock(side_effect=RuntimeError("mongo offline")))
    with pytest.raises(RuntimeError):
        await env.delete(doc.id)
    assert (await env.get(doc.id)).status == "failed"
    assert env.file_path(doc).is_file()
    assert not env.vectors.payloads(doc.id)


@pytest.mark.asyncio
async def test_reject_symlink_and_metadata_escape(env):
    doc = await create(env)
    wrong = doc.model_copy(deep=True)
    wrong.file.path = "../other.txt"
    with pytest.raises(InvalidInputError):
        env.file_path(wrong)
    path = env.file_path(doc)
    path.unlink()
    path.symlink_to(env.data_dir / "other.txt")
    with pytest.raises(InvalidInputError):
        env.file_path(doc)


@pytest.mark.asyncio
async def test_mongo_stale_filter_uses_age():
    cutoff = utcnow()
    repo = MongoDocumentRepository.__new__(MongoDocumentRepository)
    repo.col = type("Collection", (), {})()
    repo.col.update_many = AsyncMock(return_value=type("Result", (), {"modified_count": 1})())
    assert await repo.fail_stale_processing("stale", before=cutoff) == 1
    assert repo.col.update_many.call_args.args[0] == {"status": "processing", "updated_at": {"$lt": cutoff}}


@pytest.mark.asyncio
async def test_job_deadline_includes_queued_time(env, monkeypatch):
    import asyncio
    from app.services.documents import document_service

    doc = await create(env)
    monkeypatch.setattr(document_service, "JOB_TIMEOUT_SECONDS", 0.01)
    env._sem = asyncio.Semaphore(0)
    failed = await env.process(doc.id)
    assert failed.status == "failed"
    assert not env.vectors.payloads(doc.id)


@pytest.mark.asyncio
async def test_embedding_budget_applies_with_fake_embedder(env, monkeypatch):
    from app.core.config import settings

    doc = await create(env)
    monkeypatch.setattr(settings, "MAX_EMBEDDING_TOKENS", 1)
    failed = await env.process(doc.id)
    assert failed.status == "failed"
    assert not env.vectors.payloads(doc.id)


@pytest.mark.asyncio
async def test_vector_page_uses_range_and_limit():
    from app.database.qdrant import QdrantVectorRepository
    repo = QdrantVectorRepository.__new__(QdrantVectorRepository)
    repo.collection_name = "test"
    repo.client = type("Qdrant", (), {})()
    repo.client.scroll = AsyncMock(return_value=([
        type("Point", (), {"payload": {"chunk_index": 6}})(),
        type("Point", (), {"payload": {"chunk_index": 5}})(),
    ], "unused"))
    assert await repo.list_chunks("doc", offset=5, limit=2) == [{"chunk_index": 5}, {"chunk_index": 6}]
    repo.client.scroll.assert_awaited_once()
    kwargs = repo.client.scroll.call_args.kwargs
    assert kwargs["limit"] == 2
    bounds = kwargs["scroll_filter"].must[1].range
    assert (bounds.gte, bounds.lt) == (5, 7)
