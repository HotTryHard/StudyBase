from dataclasses import dataclass
from datetime import datetime
from sb_catalog.domain.models import MaterialStatus
from sb_catalog.domain.source_classifier import SourceType


@dataclass(frozen=True)
class SubmitMaterialCommand:
    collection_id: str
    user_id: str
    url: str
    title_hint: str | None = None
    language: str | None = None


@dataclass(frozen=True)
class MaterialResult:
    id: str
    collection_id: str
    source_type: SourceType
    source_url: str
    dedup_key: str
    status: MaterialStatus
    current_run_id: str
    title: str | None
    language: str | None
    created_at: datetime
