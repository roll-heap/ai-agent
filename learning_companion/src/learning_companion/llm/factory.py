"""Centralized Chat Model construction for cloud and local providers."""
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from learning_companion.infrastructure.config import get_settings


def create_chat_model() -> BaseChatModel:
    """
    根据应用配置创建聊天模型。

    GPT-6.3 Astra 使用 OpenAI Responses API，
    并且不传递自定义 temperature。
    """
    # 获取模型配置
    model_config = get_settings().model
    model_kwargs = {
        "model": model_config.model_name,
        "model_provider": model_config.provider,
        "api_key": model_config.api_key.get_secret_value(),
        "base_url": model_config.base_url,
        "timeout": model_config.timeout,
        "max_retries": model_config.max_retries,
    }

    if (
            model_config.provider == "openai"
            and model_config.model_name == "gpt-6.3-astra"
    ):
        # GPT-6.3 Astra 的工具调用要求使用 Responses API。
        model_kwargs["use_responses_api"] = True
    else:
        # 其他模型继续使用原有温度配置。
        model_kwargs["temperature"] = model_config.temperature

    return init_chat_model(**model_kwargs)
