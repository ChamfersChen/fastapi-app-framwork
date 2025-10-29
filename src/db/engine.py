from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from src.core.config import config
from src.core.log import log

db_config = config.db

async_engine: AsyncEngine = create_async_engine(
            url=db_config.sqlalchemy_database_uri,
            echo=db_config.echo,
            pool_size=db_config.pool_size,
            max_overflow=db_config.max_overflow,
            pool_timeout=db_config.pool_timeout,
            pool_recycle=db_config.pool_recycle,
        )

AsyncSessionLocal = sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

Base = declarative_base()

async def get_db_session():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()

    
async def close_connection_db() -> None:
    """
    关闭数据库连接

    :param async_engine: 数据库异步引擎
    """

    await async_engine.dispose()
    log.info("PostgreSQL Connection Closed")