from dataclasses import asdict, replace
import pytest
from sqlalchemy import update
from sb_catalog.domain.errors import DuplicateMaterialError
from sb_catalog.domain.models import Collection, Material
from sb_catalog.domain.source_classifier import SourceType
from sb_catalog.infrastructure.db.models import CollectionRow, MaterialRow
from sb_catalog.infrastructure.db.repositories import SqlAlchemyUnitOfWork
from sb_catalog.infrastructure.db.session import create_database, init_db
from tests.fakes import FixedClock, InMemoryMaterialStore, SeqIdGenerator

IDS = SeqIdGenerator()
COLLECTION, OWNER = IDS.new_id(), IDS.new_id()
NOW = FixedClock().now()


def material(**changes):
    return replace(Material.submit(id=IDS.new_id(), collection_id=COLLECTION, owner_id=OWNER,
        source_type=SourceType.AUTO, canonical_url="https://example.org", dedup_key="key",
        run_id=IDS.new_id(), now=NOW), **changes)


@pytest.fixture(params=["memory", "sql"])
async def store(request):
    if request.param == "memory":
        yield InMemoryMaterialStore()
        return
    engine, factory = create_database("sqlite+aiosqlite:///:memory:")
    await init_db(engine)
    async with factory() as session:
        session.add(CollectionRow(**asdict(Collection(COLLECTION, OWNER, "Test", "", NOW, NOW))))
        await session.commit()
    try:
        async with SqlAlchemyUnitOfWork(factory) as uow:
            yield uow.materials
    finally:
        await engine.dispose()


async def test_save_and_lookup(store):
    assert await store.find_by_dedup_key(COLLECTION, "key") is None
    row = material()
    await store.save_material(row)
    assert await store.find_by_dedup_key(COLLECTION, "key") == row.id
    assert await store.find_by_dedup_key(OWNER, "key") is None


async def test_duplicate_keeps_transaction_usable(store):
    row = material()
    await store.save_material(row)
    with pytest.raises(DuplicateMaterialError) as error:
        await store.save_material(material())
    assert error.value.details == {"existing_id": row.id}
    assert await store.find_by_dedup_key(COLLECTION, "key") == row.id
    await store.save_material(material(dedup_key="other"))


async def test_soft_deleted_key_can_be_reused(store):
    row = material()
    await store.save_material(row)
    if isinstance(store, InMemoryMaterialStore):
        store.rows[row.id].deleted_at = NOW
    else:
        await store.session.execute(update(MaterialRow).where(MaterialRow.id == row.id).values(deleted_at=NOW))
    assert await store.find_by_dedup_key(COLLECTION, "key") is None
    replacement = material()
    await store.save_material(replacement)
    assert await store.find_by_dedup_key(COLLECTION, "key") == replacement.id

