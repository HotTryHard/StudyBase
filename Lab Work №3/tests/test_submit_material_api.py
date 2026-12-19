from dataclasses import asdict
from uuid import UUID
import httpx
import pytest
from sqlalchemy import select
from sb_catalog.bootstrap import build_app
from sb_catalog.domain.models import Collection
from sb_catalog.infrastructure.db.models import CollectionRow, MaterialRow, OutboxRow
from sb_catalog.infrastructure.db.repositories import SqlAlchemyOutboxWriter
from tests.fakes import FixedClock, SeqIdGenerator

IDS = SeqIdGenerator()
COLLECTION, OWNER, OTHER = (IDS.new_id() for _ in range(3))
NOW = FixedClock().now()


@pytest.fixture
async def api():
    app = build_app("sqlite+aiosqlite:///:memory:", internal_token="test-only-secret")
    async with app.router.lifespan_context(app):
        async with app.state.session_factory() as session:
            session.add(CollectionRow(**asdict(Collection(COLLECTION, OWNER, "Demo", "", NOW, NOW))))
            await session.commit()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test",
            headers={"X-User-Id": OWNER, "X-Internal-Token": app.state.internal_token}) as client:
            yield app, client


def endpoint(collection=COLLECTION):
    return f"/api/v1/collections/{collection}/materials"


async def test_accepted_and_envelope(api):
    app, client = api
    response = await client.post(endpoint(), json={"url": "https://youtu.be/abc?utm_source=x", "title_hint": "Lecture", "language": "en"})
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "queued"
    assert body["dedup_key"] == "youtube:abc"
    assert UUID(body["id"]).version == UUID(body["current_run_id"]).version == 7
    async with app.state.session_factory() as session:
        material = (await session.scalars(select(MaterialRow))).one()
        event = (await session.scalars(select(OutboxRow))).one()
        assert material.id == body["id"] == event.material_id
        assert material.created_at.tzinfo is not None
        assert event.routing_key == "material.submitted"
        assert event.published_at is None
        assert UUID(event.event_id).version == 7
        assert event.envelope == {"event_id": event.event_id, "event_type": "material.submitted",
            "event_version": 1, "occurred_at": material.created_at.isoformat(), "producer": "catalog",
            "correlation_id": body["current_run_id"], "tenant": {"user_id": OWNER},
            "payload": {"material_id": material.id, "collection_id": COLLECTION,
                "run_id": body["current_run_id"], "source_type": "youtube", "source_url": body["source_url"],
                "language": "en", "title_hint": "Lecture"}}


@pytest.mark.parametrize("url", ["https://youtube.com/watch?v=abc&utm_source=x", "https://youtu.be/abc", "https://youtube.com/shorts/abc"])
async def test_duplicate(api, url):
    app, client = api
    first = await client.post(endpoint(), json={"url": "https://youtube.com/watch?v=abc"})
    result = await client.post(endpoint(), json={"url": url})
    assert result.status_code == 409
    assert result.json()["error"]["code"] == "DUPLICATE_MATERIAL"
    assert result.json()["error"]["details"] == {"existing_id": first.json()["id"]}


@pytest.mark.parametrize("collection,user", [(COLLECTION, OTHER), (OTHER, OWNER)])
async def test_owner_or_missing_404(api, collection, user):
    _, client = api
    response = await client.post(endpoint(collection), headers={"X-User-Id": user}, json={"url": "https://x/a"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "COLLECTION_NOT_FOUND"


@pytest.mark.parametrize("url", ["ftp://example.org", "https://x/" + "a" * 2048])
async def test_invalid_url_422(api, url):
    _, client = api
    response = await client.post(endpoint(), json={"url": url})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_URL"


@pytest.mark.parametrize("token", [None, "", "wrong", "non-ascii-\u00e9"])
async def test_authentication_401(api, token):
    app, _ = api
    headers = {"X-User-Id": OWNER}
    if token is not None:
        headers["X-Internal-Token"] = token.encode("utf-8")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(endpoint(), headers=headers, json={"url": "https://x/a"})
    assert response.status_code == 401
    assert response.json() == {"error": {"code": "INTERNAL_AUTH_FAILED", "message": "Internal authentication failed", "details": {}}}


async def test_validation_uniform(api):
    _, client = api
    response = await client.post(endpoint(), json={})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_outbox_failure_rolls_back(api, monkeypatch):
    app, client = api
    original = SqlAlchemyOutboxWriter.add_event
    async def fail(self, event):
        await original(self, event)
        raise RuntimeError("Forced outbox failure")
    monkeypatch.setattr(SqlAlchemyOutboxWriter, "add_event", fail)
    with pytest.raises(RuntimeError, match="Forced outbox failure"):
        await client.post(endpoint(), json={"url": "https://example.org/a"})
    async with app.state.session_factory() as session:
        assert list(await session.scalars(select(MaterialRow))) == []
        assert list(await session.scalars(select(OutboxRow))) == []
    monkeypatch.setattr(SqlAlchemyOutboxWriter, "add_event", original)
    assert (await client.post(endpoint(), json={"url": "https://example.org/a"})).status_code == 202


def test_token_configuration(monkeypatch):
    monkeypatch.delenv("SB_INTERNAL_TOKEN", raising=False)
    first, second = build_app(), build_app()
    assert first.state.internal_token != second.state.internal_token
    assert len(first.state.internal_token) >= 32
    monkeypatch.setenv("SB_INTERNAL_TOKEN", "environment-secret")
    assert build_app().state.internal_token == "environment-secret"
    assert build_app(internal_token="explicit").state.internal_token == "explicit"
