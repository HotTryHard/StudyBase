from typing import Any


class CatalogError(Exception):
    def __init__(self, code: str, status_code: int, message: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code, self.status_code, self.message = code, status_code, message
        self.details = details or {}


class CollectionNotFoundError(CatalogError):
    def __init__(self, collection_id: str):
        super().__init__("COLLECTION_NOT_FOUND", 404, "Collection not found", {"collection_id": collection_id})


class InvalidUrlError(CatalogError):
    def __init__(self, reason: str):
        super().__init__("INVALID_URL", 422, reason)


class DuplicateMaterialError(CatalogError):
    def __init__(self, existing_id: str):
        super().__init__("DUPLICATE_MATERIAL", 409, "Material already exists", {"existing_id": existing_id})


class InvalidTransitionError(CatalogError):
    def __init__(self, current: str, target: str):
        super().__init__("INVALID_TRANSITION", 409, "Invalid material transition", {"current": current, "target": target})
