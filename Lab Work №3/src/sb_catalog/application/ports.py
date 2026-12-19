from datetime import datetime
from types import TracebackType
from typing import Protocol
from sb_catalog.domain.models import Collection, Material, OutboxEvent


class CollectionOwnershipReader(Protocol):
    async def get_for_owner(self, collection_id: str, user_id: str) -> Collection | None: ...


class MaterialStore(Protocol):
    async def find_by_dedup_key(self, collection_id: str, dedup_key: str) -> str | None: ...
    async def save_material(self, material: Material) -> None: ...


class OutboxWriter(Protocol):
    async def add_event(self, event: OutboxEvent) -> None: ...


class UnitOfWork(Protocol):
    collections: CollectionOwnershipReader
    materials: MaterialStore
    outbox: OutboxWriter
    async def __aenter__(self) -> "UnitOfWork": ...
    async def __aexit__(self, exc_type: type[BaseException] | None, exc: BaseException | None,
                        tb: TracebackType | None) -> None: ...
    async def commit(self) -> None: ...
    async def rollback(self) -> None: ...


class Clock(Protocol):
    def now(self) -> datetime: ...


class IdGenerator(Protocol):
    def new_id(self) -> str: ...
