from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase
from app.core.config import settings

class Base(DeclarativeBase):
    pass

engine = create_async_engine(
    settings.database_url,
    echo=False,
    connect_args={"check_same_thread": False}
)

async_session_maker = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)

async def get_db():
    async with async_session_maker() as session:
        try:
            yield session
        finally:
            await session.close()

async def init_db():
    settings.ensure_directories()
    # Import all models to register with Base.metadata
    from app.models.channel import Channel
    from app.models.video import Video
    from app.models.job import Job
    from app.models.job_event import JobEvent
    from app.models.oauth_state import OAuthState
    from app.models.setting import Setting

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
