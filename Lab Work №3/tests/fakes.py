from copy import deepcopy
from datetime import UTC, datetime
from uuid import UUID
from sb_catalog.domain.errors import DuplicateMaterialError


class InMemoryCollectionReader:
    def __init__(self, rows):
        self.rows = rows

    async def get_for_owner(self, collection_id, user_id):
        row = self.rows.get(collection_id)
        return row if row and row.owner_id == user_id and row.deleted_at is None else None


class InMemoryMaterialStore:
    def __init__(self, rows=None):
        self.rows = rows if rows is not None else {}

    async def find_by_dedup_key(self, collection_id, dedup_key):
        return next((m.id for m in self.rows.values() if m.collection_id == collection_id
                     and m.dedup_key == dedup_key and m.deleted_at is None), None)

    async def save_material(self, material):
        existing = await self.find_by_dedup_key(material.collection_id, material.dedup_key)
        if existing and material.deleted_at is None:
            raise DuplicateMaterialError(existing)
        self.rows[material.id] = deepcopy(material)


class InMemoryOutboxWriter:
    def __init__(self, rows):
        self.rows = rows

    async def add_event(self, event):
        self.rows.append(deepcopy(event))


class InMemoryUnitOfWork:
    def __init__(self, collections=None):
        self.collection_rows = collections or {}
        self.material_rows, self.event_rows = {}, []

    async def __aenter__(self):
        self.collections = InMemoryCollectionReader(self.collection_rows)
        self.materials = InMemoryMaterialStore(deepcopy(self.material_rows))
        self.outbox = InMemoryOutboxWriter(deepcopy(self.event_rows))
        return self

    async def __aexit__(self, *args):
        await self.rollback()

    async def commit(self):
        self.material_rows = deepcopy(self.materials.rows)
        self.event_rows = deepcopy(self.outbox.rows)

    async def rollback(self):
        self.materials.rows = deepcopy(self.material_rows)
        self.outbox.rows = deepcopy(self.event_rows)


class FixedClock:
    def now(self):
        return datetime(2026, 1, 1, tzinfo=UTC)


class SeqIdGenerator:
    def __init__(self):
        self.value = 0

    def new_id(self):
        self.value += 1
        return str(UUID(int=self.value))
