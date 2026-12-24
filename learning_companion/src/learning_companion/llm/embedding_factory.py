from langchain.embeddings import init_embeddings
from langchain_core.embeddings import Embeddings

from learning_companion.infrastructure.config import EmbeddingSettings


def create_embeddings(config:EmbeddingSettings) -> Embeddings:
    """
    创建Embeddings实例
    目前使用 Ollama 提供的 Embedding 模型。
    返回 LangChain Embeddings 抽象，
    避免业务层依赖 Ollama 的具体实现。
    :param config:
    :return:
    """
    return init_embeddings(model=config.model_name, base_url=config.base_url)