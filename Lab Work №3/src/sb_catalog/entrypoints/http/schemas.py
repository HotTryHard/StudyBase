from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict
from sb_catalog.domain.models import MaterialStatus
from sb_catalog.domain.source_classifier import SourceType


class SubmitMaterialRequest(BaseModel):
    url: str
    title_hint: str | None = None
    language: str | None = None


class MaterialResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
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


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any]


class ErrorResponse(BaseModel):
    error: ErrorDetail
