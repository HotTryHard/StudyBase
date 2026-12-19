from dataclasses import asdict
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sb_catalog.domain.errors import DuplicateMaterialError
from sb_catalog.domain.models import Collection, Material, OutboxEvent
from .models import CollectionRow, MaterialRow, OutboxRow


class SqlAlchemyCollectionReader:
    def __init__(self, session):
        self.session = session

    async def get_for_owner(self, collection_id: str, user_id: str) -> Collection | None:
        row = await self.session.scalar(select(CollectionRow).where(
            CollectionRow.id == collection_id, CollectionRow.owner_id == user_id, CollectionRow.deleted_at.is_(None)))
        return Collection(**{name: getattr(row, name) for name in Collection.__dataclass_fields__}) if row else None


class SqlAlchemyMaterialStore:
    def __init__(self, session):
        self.session = session

    async def find_by_dedup_key(self, collection_id: str, dedup_key: str) -> str | None:
        return await self.session.scalar(select(MaterialRow.id).where(
            MaterialRow.collection_id == collection_id, MaterialRow.dedup_key == dedup_key,
            MaterialRow.deleted_at.is_(None)))

    async def save_material(self, material: Material) -> None:
        try:
            # A failed insert must not poison the enclosing UoW before the conflict lookup.
            async with self.session.begin_nested():
                self.session.add(MaterialRow(**asdict(material)))
                await self.session.flush()
        except IntegrityError as exc:
            original = exc.orig
            cause = getattr(original, "__cause__", None)
            constraint = getattr(getattr(original, "diag", None), "constraint_name", None)
            constraint = constraint or getattr(cause, "constraint_name", None)
            sqlite_duplicate = (getattr(original, "sqlite_errorname", None) == "SQLITE_CONSTRAINT_UNIQUE"
                                and "UNIQUE constraint failed: materials.collection_id, materials.dedup_key" in str(original))
            if constraint == "uq_materials_active_dedup" or sqlite_duplicate:
                existing = await self.find_by_dedup_key(material.collection_id, material.dedup_key)
                if existing is not None:
                    raise DuplicateMaterialError(existing) from exc
            raise


class SqlAlchemyOutboxWriter:
    def __init__(self, session):
        self.session = session

    async def add_event(self, event: OutboxEvent) -> None:
        self.session.add(OutboxRow(**asdict(event)))
        await self.session.flush()


class SqlAlchemyUnitOfWork:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def __aenter__(self):
        self.session = self.session_factory()
        await self.session.begin()
        # Explicit BEGIN also protects savepoints under sqlite's legacy transaction mode.
        if self.session.bind.dialect.name == "sqlite":
            from sqlalchemy import text
            await self.session.execute(text("BEGIN"))
        self.collections = SqlAlchemyCollectionReader(self.session)
        self.materials = SqlAlchemyMaterialStore(self.session)
        self.outbox = SqlAlchemyOutboxWriter(self.session)
        return self

    async def __aexit__(self, exc_type, exc, tb):
        try:
            await self.rollback()
        finally:
            await self.session.close()

    async def commit(self):
        await self.session.commit()

    async def rollback(self):
        await self.session.rollback()
