import hmac
from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Depends, Header, Request
from sb_catalog.application.dto import SubmitMaterialCommand
from sb_catalog.domain.errors import CatalogError
from .schemas import ErrorResponse, MaterialResponse, SubmitMaterialRequest


def require_internal_token(request: Request, x_internal_token: Annotated[str | None, Header()] = None):
    if not hmac.compare_digest((x_internal_token or "").encode(), request.app.state.internal_token.encode()):
        raise CatalogError("INTERNAL_AUTH_FAILED", 401, "Internal authentication failed")


router = APIRouter(dependencies=[Depends(require_internal_token)])


@router.post("/api/v1/collections/{collection_id}/materials", status_code=202, response_model=MaterialResponse,
             responses={code: {"model": ErrorResponse} for code in (401, 404, 409, 422)})
async def submit_material(collection_id: UUID, body: SubmitMaterialRequest, request: Request,
                          x_user_id: Annotated[UUID, Header()]):
    return await request.app.state.submit_material.execute(SubmitMaterialCommand(
        collection_id=str(collection_id), user_id=str(x_user_id), url=body.url,
        title_hint=body.title_hint, language=body.language))
