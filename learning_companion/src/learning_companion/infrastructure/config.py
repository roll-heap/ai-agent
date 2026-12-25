"""Application configuration."""
from datetime import time
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, BaseModel, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from learning_companion.utils.utils import AgentUtils


class LoggingSettings(BaseModel):
    """日志配置。"""
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(default="INFO")
    directory: Path = Field(default=Path("logs"))
    file_name: str = Field(default="learning_companion.log")
    # 日志文件最大容量，单位为字节
    rotation_size_bytes: int = Field(default=2 * 1024**3)
    # 每天触发时间轮转的时间
    rotation_at: time = Field(default=time(0, 0, 0))
    retention_days: int = Field(default=30)
    compression: Literal["gz"] = Field(default="gz")
    enqueue: bool = Field(default=True)
    output_format: Literal["text", "json"] = Field(default="text")

class TraceSettings(BaseModel):
    """分布式追踪配置。"""
    service_name: str = Field(default="learning-companion")


class ModelSettings(BaseModel):
    """主模型配置"""
    model_name:str
    provider:str
    api_key:SecretStr
    base_url:str
    temperature:float=Field(ge=0.0, le=2.0)
    timeout:int
    max_retries:int

class PgSqlSettings(BaseModel):
    """PostgreSql数据库配置"""
    host:str
    port:int
    database:str
    user:SecretStr
    password:SecretStr
    #数据库连接池配置
    pool_min_size:int=Field(default=10, ge=1)
    pool_max_size:int=Field(default=10, ge=1)
    pool_timeout:float=Field(default=30, gt=0)
    pool_alchemy_size:int=Field(default=10, ge=1)

class OSSSettings(BaseModel):
    """阿里云OSS配置"""
    enabled: bool = Field(default=False)
    region: str | None = Field(default=None)
    bucket: str | None = Field(default=None)
    endpoint: str | None = Field(default=None)
    max_upload_size_bytes: int = Field(default=50 * 1024 * 1024, gt=0)
    presigned_url_expires_seconds: int = Field(default=300, gt=0, le=7 * 24 * 60 * 60)
    connect_timeout_seconds: float = Field(default=10, gt=0)
    readwrite_timeout_seconds: float = Field(default=60, gt=0)
    retry_max_attempts: int = Field(default=3, ge=0)
    access_key_id: SecretStr | None = Field(default=None,)
    access_key_secret: SecretStr | None = Field(default=None)

    @model_validator(mode="after")
    def validate_oss_settings(self):
        if self.enabled:
            if not self.region or not self.region.strip():
                raise ValueError("启用 OSS 时必须配置 region")
            if not self.bucket or not self.bucket.strip():
                raise ValueError("启用 OSS 时必须配置 bucket")
        return self




class Settings(BaseSettings):
    """application settings"""

    model_config = SettingsConfigDict(
        env_file=str(AgentUtils.get_project_root() / ".env"),  # 指定 .env 文件
        env_file_encoding="utf-8",  # 文件编码
        case_sensitive=False,  # 环境变量名不区分大小写
        extra="ignore",  # 忽略未定义的额外字段
        env_prefix="",  # 无前缀（保持默认）
        validate_default=True,  # 验证默认值
        env_nested_delimiter=".",  # 使用 Pydantic Settings 的嵌套环境变量，需要确保配置了
    )

    app_name: str = Field(default="Learning Companion")
    app_env: str = Field(default="dev")
    debug: bool = Field(default=False)

    # =========日志相关==========
    logging: LoggingSettings = Field(default_factory=LoggingSettings,)
    tracing: TraceSettings = Field(default_factory=TraceSettings)
    model: ModelSettings = Field(default_factory=ModelSettings)
    pgsql:PgSqlSettings = Field(default_factory=PgSqlSettings)
    oss: OSSSettings = Field(default_factory=OSSSettings)

@lru_cache
def get_settings() -> Settings:
    """return the cached application settings"""
    return Settings()

if __name__=="__main__":
    settings = get_settings()
    print(settings.model_dump())

