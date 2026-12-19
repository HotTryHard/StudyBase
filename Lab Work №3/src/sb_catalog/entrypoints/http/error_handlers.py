from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sb_catalog.domain.errors import CatalogError
from .schemas import ErrorDetail, ErrorResponse


def register_error_handlers(app: FastAPI):
    @app.exception_handler(CatalogError)
    async def catalog_error(request: Request, exc: CatalogError):
        return JSONResponse(status_code=exc.status_code, content=ErrorResponse(error=ErrorDetail(
            code=exc.code, message=exc.message, details=exc.details)).model_dump())

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return JSONResponse(status_code=422, content=ErrorResponse(error=ErrorDetail(
            code="VALIDATION_ERROR", message="Invalid request", details={})).model_dump())
