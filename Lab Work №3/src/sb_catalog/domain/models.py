from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

from .errors import InvalidTransitionError
from .source_classifier import SourceType


class MaterialStatus(StrEnum):
    QUEUED = "queued"
    FETCHING = "fetching"
    EXTRACTING = "extracting"
    CHUNKING = "chunking"
    INDEXING = "indexing"
    READY = "ready"
    FAILED = "failed"
    DELETED = "deleted"


@dataclass
class Collection:
    id: str
    owner_id: str
    title: str
    description: str
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None = None


@dataclass
class Material:
    id: str
    collection_id: str
    owner_id: str
    source_type: SourceType
    source_url: str
    dedup_key: str
    current_run_id: str
    status: MaterialStatus
    created_at: datetime
    updated_at: datetime
    title: str | None = None
    language: str | None = None
    deleted_at: datetime | None = None

    @classmethod
    def submit(cls, *, id: str, collection_id: str, owner_id: str, source_type: SourceType,
               canonical_url: str, dedup_key: str, run_id: str, now: datetime,
               title_hint: str | None = None, language: str | None = None) -> "Material":
        return cls(id, collection_id, owner_id, source_type, canonical_url, dedup_key, run_id,
                   MaterialStatus.QUEUED, now, now, title_hint, language)

    def transition_to(self, target: MaterialStatus, now: datetime) -> None:
        next_stage = {MaterialStatus.QUEUED: MaterialStatus.FETCHING,
                      MaterialStatus.FETCHING: MaterialStatus.EXTRACTING,
                      MaterialStatus.EXTRACTING: MaterialStatus.CHUNKING,
                      MaterialStatus.CHUNKING: MaterialStatus.INDEXING,
                      MaterialStatus.INDEXING: MaterialStatus.READY}
        allowed = self.status != MaterialStatus.DELETED and (
            target == MaterialStatus.DELETED or target == next_stage.get(self.status)
            or (target == MaterialStatus.FAILED and self.status in next_stage))
        if not allowed:
            raise InvalidTransitionError(self.status, target)
        self.status, self.updated_at = target, now
        if target == MaterialStatus.DELETED:
            self.deleted_at = now


@dataclass
class OutboxEvent:
    event_id: str
    material_id: str
    routing_key: str
    envelope: dict[str, Any]
    created_at: datetime

    @classmethod
    def material_submitted(cls, *, event_id: str, material: Material, now: datetime) -> "OutboxEvent":
        return cls(event_id, material.id, "material.submitted", {
            "event_id": event_id, "event_type": "material.submitted", "event_version": 1,
            "occurred_at": now.isoformat(), "producer": "catalog",
            "correlation_id": material.current_run_id, "tenant": {"user_id": material.owner_id},
            "payload": {"material_id": material.id, "collection_id": material.collection_id,
                        "run_id": material.current_run_id, "source_type": material.source_type.value,
                        "source_url": material.source_url, "language": material.language, "title_hint": material.title},
        }, now)
