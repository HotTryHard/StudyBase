from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from .models import Base

DEFAULT_DATABASE_URL = "sqlite+aiosqlite:///./catalog.db"


def create_database(database_url: str):
    engine = create_async_engine(database_url)
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine.sync_engine, "connect")
        def enable_foreign_keys(connection, record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return engine, async_sessionmaker(engine, expire_on_commit=False)


async def init_db(engine):
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
