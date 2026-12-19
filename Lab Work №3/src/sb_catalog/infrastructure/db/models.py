from datetime import UTC, datetime
from typing import Any
from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, JSON, SmallInteger, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator):
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None:
            if value.tzinfo is None:
                raise ValueError("Timezone-aware datetime required")
            return value.astimezone(UTC)
        return None

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


class Base(DeclarativeBase):
    type_annotation_map = {str: Text(), datetime: UTCDateTime(), dict[str, Any]: JSON().with_variant(JSONB(), "postgresql")}


class CollectionRow(Base):
    __tablename__ = "collections"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    owner_id: Mapped[str] = mapped_column(Uuid(as_uuid=False))
    title: Mapped[str]
    description: Mapped[str]
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]
    deleted_at: Mapped[datetime | None]


class MaterialRow(Base):
    __tablename__ = "materials"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    collection_id: Mapped[str] = mapped_column(ForeignKey("collections.id"))
    owner_id: Mapped[str] = mapped_column(Uuid(as_uuid=False))
    source_type: Mapped[str]
    resolved_source_type: Mapped[str | None]
    source_url: Mapped[str | None]
    final_url: Mapped[str | None]
    dedup_key: Mapped[str]
    title: Mapped[str | None]
    language: Mapped[str | None]
    status: Mapped[str]
    progress_percent: Mapped[int | None] = mapped_column(SmallInteger)
    failed_stage: Mapped[str | None]
    error_code: Mapped[str | None]
    current_run_id: Mapped[str] = mapped_column(Uuid(as_uuid=False))
    raw_key: Mapped[str | None]
    extracted_key: Mapped[str | None]
    chunks_key: Mapped[str | None]
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]
    deleted_at: Mapped[datetime | None] = mapped_column()
    __table_args__ = (Index("uq_materials_active_dedup", "collection_id", "dedup_key", unique=True,
                            sqlite_where=deleted_at.is_(None), postgresql_where=deleted_at.is_(None)),)


class MaterialStageRunRow(Base):
    __tablename__ = "material_stage_runs"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    material_id: Mapped[str] = mapped_column(ForeignKey("materials.id"))
    run_id: Mapped[str] = mapped_column(Uuid(as_uuid=False))
    stage: Mapped[str]
    status: Mapped[str]
    attempt: Mapped[int] = mapped_column(SmallInteger)
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    error_code: Mapped[str | None]
    error_message: Mapped[str | None]
    metrics: Mapped[dict[str, Any]]
    __table_args__ = (UniqueConstraint("material_id", "run_id", "stage"),)


class OutboxRow(Base):
    __tablename__ = "outbox"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), unique=True)
    material_id: Mapped[str] = mapped_column(ForeignKey("materials.id"))
    routing_key: Mapped[str]
    envelope: Mapped[dict[str, Any]]
    created_at: Mapped[datetime]
    published_at: Mapped[datetime | None]


class InboxRow(Base):
    __tablename__ = "inbox"
    consumer: Mapped[str] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    material_id: Mapped[str | None] = mapped_column(ForeignKey("materials.id"))
    processed_at: Mapped[datetime]
