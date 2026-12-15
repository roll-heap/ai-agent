"""Centralized Chat Model construction for cloud and local providers."""
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from learning_companion.infrastructure.config import get_settings


def create_chat_model() -> BaseChatModel:
    """
    根据应用配置创建聊天模型，当前通过OpenAI兼容协议连接本地Ollama服务
    :return:
    """
    # 获取模型配置
    model_config = get_settings().model
    return init_chat_model(
        model = model_config.model_name,
        model_provider = model_config.provider,
        api_key = model_config.api_key.get_secret_value(),
        base_url = model_config.base_url,
        temperature = model_config.temperature,
        timeout = model_config.timeout,
        max_retries = model_config.max_retries
    )

llm = create_chat_model()
print(type(llm))
response = llm.invoke("你好，你是谁？")
print(response.content)
