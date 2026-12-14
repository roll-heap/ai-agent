"""Application configuration; settings will be introduced with the first use case."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

from learning_companion.utils.utils import AgentUtils


class Settings(BaseSettings):
    # 获取当前文件（settings.py）所在目录的父目录（即项目根目录）
    BASE_DIR = AgentUtils.get_project_root("learning_companion")
    ENV_FILE = BASE_DIR / ".env"

    """application settings"""
    SettingsConfigDict(
        env_file=str(ENV_FILE),  # 指定 .env 文件
        env_file_encoding="utf-8",  # 文件编码
        case_sensitive=False,  # 环境变量名不区分大小写
        extra="ignore",  # 忽略未定义的额外字段
        env_prefix="",  # 无前缀（保持默认）
        validate_default=True,  # 不验证默认值（提升启动速度）
        env_nested_delimiter="__",  # 使用 Pydantic Settings 的嵌套环境变量，需要确保配置了
    )

    app_name:str="AI Learning Companion"
    app_env:str="development"
    debug:bool=True


    @lru_cache
    def get_settings(self) -> Settings:
        """return the cached application settings"""
        return Settings()
