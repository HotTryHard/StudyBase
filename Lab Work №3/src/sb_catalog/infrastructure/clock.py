from datetime import UTC, datetime
from uuid_utils import uuid7


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class Uuid7Generator:
    def new_id(self) -> str:
        return str(uuid7())
