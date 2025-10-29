from functools import lru_cache

import yaml
from pydantic import SecretStr
from pydantic_settings import BaseSettings
from sqlalchemy import URL

from src.core.profile import Profile


class AppConfig(BaseSettings):
    """
    FastAPI的应用配置
    """

    # 应用名称
    name: str
    # 应用描述
    description: str
    # 应用接口
    api: str
    # 应用主机地址
    host: str
    # 应用端口
    port: int
    # uvicorn应用入口
    uvicorn: str
    # 应用版本
    version: str
    # 是否自动重载应用
    reload: bool


class DatabaseConfig(BaseSettings):
    """
    PostgreSQL配置
    """

    # 数据库主机地址
    host: str
    # 数据库端口
    port: int
    # 数据库用户名
    username: str
    # 数据库密码
    password: SecretStr
    # 数据库名称
    database: str
    # 数据库连接配置
    driver_name: str
    # 是否开启sqlalchemy日志
    echo: bool
    # 允许溢出连接池大小的最大连接数
    max_overflow: int
    # 连接池大小，0表示连接数无限制
    pool_size: int
    # 连接回收时间（单位：秒）
    pool_recycle: int
    # 连接池中没有线程可用时，最多等待的时间（单位：秒）
    pool_timeout: int

    @property
    def sqlalchemy_database_uri(self) -> URL:
        """
        生成 SQLAlchemy 数据库连接 URI

        :return: SQLAlchemy URI
        """
        return URL.create(
            drivername=self.driver_name,
            username=self.username,
            password=self.password.get_secret_value(),
            host=self.host,
            port=self.port,
            database=self.database,
        )


class RedisConfig(BaseSettings):
    """
    Redis配置
    """

    # Redis主机地址
    host: str
    # Redis端口
    port: int
    # Redis用户名
    username: str
    # Redis密码
    password: str
    # Redis数据库索引
    db: int

class AccountConfig(BaseSettings):
    edition: str
    refresh_token_expire_days: int
    access_token_expire_minutes: int

class PassportConfig(BaseSettings):
    """
    Passport配置
    """
    # 密钥
    secret_key: str
    # 签名算法
    algorithm: str

class BaseConfig(BaseSettings):
    """
    基础配置所有环境通用的配置
    """

    # 基础配置
    app: AppConfig
    # PostgreSQL配置
    db: DatabaseConfig
    # Redis配置
    redis: RedisConfig
    # 账号配置
    account: AccountConfig
    # 密码配置
    passport: PassportConfig




@lru_cache
def get_config(config_file="config.yaml", env=None) -> BaseConfig:
    """
    获取对应的环境变量

    :return: 不同环境对应的配置类对象
    """
    # 获取项目根目录
    project_root = Profile.get_project_root()
    # 获取config文件路径
    config_path = project_root.joinpath(config_file)
    # 读取 yaml 配置文件
    with open(config_path, encoding="utf-8") as f:
        yaml_config = yaml.safe_load(f)

    # 获取环境是dev还是prod
    if env:
        yaml_config["env"] = env
    else:
        env = yaml_config.get("env", "dev")

    # 根据环境获取对应的配置
    env_config = yaml_config.get(env, {})

    # 返回对应的配置类实例
    return BaseConfig(**env_config)

config = get_config()