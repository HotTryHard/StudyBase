from dataclasses import asdict, replace

import pytest
from sqlalchemy.exc import IntegrityError

from sb_catalog.domain.models import Collection, Material
from sb_catalog.domain.source_classifier import SourceType
from sb_catalog.infrastructure.db.models import CollectionRow
from sb_catalog.infrastructure.db.repositories import SqlAlchemyUnitOfWork
from sb_catalog.infrastructure.db.session import create_database, init_db
from tests.fakes import FixedClock, SeqIdGenerator


async def test_unrelated_integrity_errors_not_disguised():
    ids = SeqIdGenerator()
    collection_id, owner_id = ids.new_id(), ids.new_id()
    now = FixedClock().now()
    engine, factory = create_database("sqlite+aiosqlite:///:memory:")
    try:
        await init_db(engine)
        async with factory() as session:
            collection = Collection(collection_id, owner_id, "Test", "", now, now)
            session.add(CollectionRow(**asdict(collection)))
            await session.commit()
        async with SqlAlchemyUnitOfWork(factory) as uow:
            row = Material.submit(
                id=ids.new_id(), collection_id=collection_id, owner_id=owner_id,
                source_type=SourceType.AUTO, canonical_url="https://example.org",
                dedup_key="key", run_id=ids.new_id(), now=now,
            )
            await uow.materials.save_material(row)
            with pytest.raises(IntegrityError):
                await uow.materials.save_material(replace(row, dedup_key="different"))
            with pytest.raises(IntegrityError):
                await uow.materials.save_material(replace(
                    row, id=ids.new_id(), collection_id=ids.new_id(), dedup_key="missing-fk",
                ))
            assert await uow.materials.find_by_dedup_key(collection_id, "key") == row.id
    finally:
        await engine.dispose()
