from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.core.config import config
from src.core.log import LogHelpers, log
from src.db.engine import Base, async_engine, close_connection_db
from src.db.redis import close_connection_redis
from src.middleware.token_middleware import TokenMiddleware

# 导入路由
from src.router import account as account_routes


async def startup_services(app: FastAPI):
    """
    初始化服务

    :param app: FastAPI应用程序实例
    """
    # 初始化日志配置 拦截器
    LogHelpers.init_config()
    # 初始化db
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        log.info("Database Initialized")


async def close_services(app: FastAPI):
    """
    关闭服务

    :param app: FastAPI应用程序实例
    """
    await close_connection_db()
    await close_connection_redis()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI应用程序的生命周期管理器

    :param app: FastAPI应用程序实例
    """

    # 初始化服务
    await startup_services(app)

    log.info(f"{config.app.name} Startup Success")

    yield

    # 关闭服务
    await close_services(app)
    log.info(f"{config.app.name} Close Success")

# 初始化FastAPI对象
app = FastAPI(
    title=config.app.name,
    description=config.app.description,
    version=config.app.version,
    lifespan=lifespan,
)

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
WHITELIST_PATHS = [
    "/account/login",
    "/account/regist",
]
app.add_middleware(TokenMiddleware, whitelist_paths=WHITELIST_PATHS)

# 注册路由
app.include_router(account_routes.router)


@app.get("/")
async def hello():
    return {"message": "Hello World"}