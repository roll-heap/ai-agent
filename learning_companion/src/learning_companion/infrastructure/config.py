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
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(default="INFO", validation_alias="LEVEL")
    directory: Path = Field(default=Path("logs"), validation_alias="DIRECTORY")
    file_name: str = Field(default="learning_companion.log", validation_alias="FILE_NAME")
    # 日志文件最大容量，单位为字节
    rotation_size_bytes: int = Field(default=2 * 1024**3, validation_alias="ROTATION_SIZE_BYTES")
    # 每天触发时间轮转的时间
    rotation_at: time = Field(default=time(0, 0, 0), validation_alias="ROTATION_AT")
    retention_days: int = Field(default=30, validation_alias="RETENTION_DAYS")
    compression: Literal["gz"] = Field(default="gz", validation_alias="COMPRESSION")
    enqueue: bool = Field(default=True, validation_alias="ENQUEUE")
    output_format: Literal["text", "json"] = Field(default="text", validation_alias="OUTPUT_FORMAT")

class TraceSettings(BaseModel):
    """分布式追踪配置。"""
    service_name: str = Field(default="learning-companion", validation_alias="SERVICE_NAME",)


class ModelSettings(BaseModel):
    """主模型配置"""
    model_name:str = Field(validation_alias="MODEL_NAME")
    provider:str=Field(validation_alias="PROVIDER")
    api_key:SecretStr=Field(validation_alias="API_KEY")
    base_url:str=Field(validation_alias="BASE_URL")
    temperature:float=Field(ge=0.0, le=2.0,validation_alias="TEMPERATURE")
    timeout:int=Field(validation_alias="TIMEOUT")
    max_retries:int=Field(validation_alias="MAX_RETRIES")

class PgSqlSettings(BaseModel):
    """PostgreSql数据库配置"""
    host:str=Field(validation_alias="HOST")
    port:int=Field(validation_alias="PORT")
    database:str=Field(validation_alias="DATABASE")
    user:SecretStr=Field(validation_alias="USER")
    password:SecretStr=Field(validation_alias="PASSWORD")
    #数据库连接池配置
    pool_min_size:int=Field(default=10, ge=1, validation_alias="POOL_MIN_SIZE")
    pool_max_size:int=Field(default=10, ge=1, validation_alias="POOL_MAX_SIZE")
    pool_timeout:float=Field(default=30, gt=0, validation_alias="POOL_TIMEOUT")
    pool_alchemy_size:int=Field(default=10, ge=1, validation_alias="POOL_ALCHEMY_SIZE")

class OSSSettings(BaseModel):
    """阿里云OSS配置"""
    enabled: bool = Field(default=False, validation_alias="ENABLED",)
    region: str | None = Field(default=None, validation_alias="REGION",)
    bucket: str | None = Field(default=None, validation_alias="BUCKET",)
    endpoint: str | None = Field(default=None, validation_alias="ENDPOINT",)
    max_upload_size_bytes: int = Field(default=50 * 1024 * 1024, gt=0, validation_alias="MAX_UPLOAD_SIZE_BYTES",)
    presigned_url_expires_seconds: int = Field(default=300, gt=0, le=7 * 24 * 60 * 60, validation_alias="PRESIGNED_URL_EXPIRES_SECONDS",)
    connect_timeout_seconds: float = Field(default=10, gt=0, validation_alias="CONNECT_TIMEOUT_SECONDS",)
    readwrite_timeout_seconds: float = Field(default=60, gt=0, validation_alias="READWRITE_TIMEOUT_SECONDS",)
    retry_max_attempts: int = Field(default=3, ge=0, validation_alias="RETRY_MAX_ATTEMPTS",)
    access_key_id: SecretStr | None = Field(default=None, validation_alias="ACCESS_KEY_ID",)
    access_key_secret: SecretStr | None = Field(default=None, validation_alias="ACCESS_KEY_SECRET",)

    @model_validator(mode="after")
    def validate_oss_settings(self):
        if self.enabled:
            if not self.region or not self.region.strip():
                raise ValueError("启用 OSS 时必须配置 region")
            if not self.bucket or not self.bucket.strip():
                raise ValueError("启用 OSS 时必须配置 bucket")
        return self

class EmbeddingSettings(BaseSettings):
    """
    Embedding 模型配置。
    """
    # Embedding 模型名称
    model_name:str = Field(validation_alias="MODEL_NAME")
    # 服务地址
    base_url:str = Field(validation_alias="BASE_URL")

class KnowledgeProcessingSettings(BaseSettings):
    """
    知识文档解析与切分配置。
    """
    # SemanticSplitter 的语义断点百分位阈值。 阈值越高，通常越不容易切分。
    breakpoint_percentile_threshold: int = Field(ge=0, le=100, validation_alias="PERCENTILE_THRESHOLD")
    # 计算语义相似度时考虑的相邻句子数量。
    buffer_size: int = Field(ge=1, validation_alias="BUFFER_SIZE")
    # 单个 Chunk 的最大 Token 数。
    chunk_size: int = Field(gt=0, validation_alias="CHUNK_SIZE")
    # 相邻 Chunk 的重叠 Token 数
    chunk_overlap: int = Field(ge=0, validation_alias="CHUNK_OVERLAP")



class Settings(BaseSettings):
    """application settings"""

    model_config = SettingsConfigDict(
        env_file=str(AgentUtils.get_project_root() / ".env"),  # 指定 .env 文件
        env_file_encoding="utf-8",  # 文件编码
        case_sensitive=False,  # 环境变量名不区分大小写
        extra="ignore",  # 忽略未定义的额外字段
        env_prefix="",  # 无前缀（保持默认）
        validate_default=True,  # 验证默认值
        env_nested_delimiter="__",  # 使用 Pydantic Settings 的嵌套环境变量，需要确保配置了
    )

    app_name: str = Field(default="Learning Companion", validation_alias="APP_NAME")
    app_env: str = Field(default="dev", validation_alias="APP_ENV")
    debug: bool = Field(default=False, validation_alias="DEBUG")

    # =========日志相关==========
    logging: LoggingSettings = Field(default_factory=LoggingSettings, validation_alias="LOGGING")
    tracing: TraceSettings = Field(default_factory=TraceSettings, validation_alias="TRACING")
    model: ModelSettings = Field(default_factory=ModelSettings, validation_alias="MODEL")
    pgsql:PgSqlSettings = Field(default_factory=PgSqlSettings, validation_alias="PGSQL")
    oss: OSSSettings = Field(default_factory=OSSSettings, validation_alias="OSS")
    embedding: EmbeddingSettings = Field(default_factory=EmbeddingSettings, validation_alias="EMBEDDING")
    knowledge_processing: KnowledgeProcessingSettings = Field(default_factory=KnowledgeProcessingSettings, validation_alias="KNOWLEDGE_PROCESSING")

@lru_cache
def get_settings() -> Settings:
    """return the cached application settings"""
    return Settings()

# settings = get_settings()
# print(settings.pgsql.model_dump())

