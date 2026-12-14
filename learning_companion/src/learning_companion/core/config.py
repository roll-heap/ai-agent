"""Application configuration; settings will be introduced with the first use case."""
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from learning_companion.utils.utils import AgentUtils

class Settings(BaseSettings):
    # 获取当前文件（settings.py）所在目录的父目录（即项目根目录）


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

    app_name:str = Field(default="Learning Companion", alias="APP_NAME")
    app_env:str = Field(default="dev", alias="APP_ENV")
    debug:bool = Field(default=False, alias="DEBUG")


@lru_cache
def get_settings() -> Settings:
    """return the cached application settings"""
    return Settings()
