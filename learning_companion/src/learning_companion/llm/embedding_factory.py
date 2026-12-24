from langchain.embeddings import init_embeddings
from langchain_core.embeddings import Embeddings

from learning_companion.infrastructure.config import EmbeddingSettings


def create_embeddings(embedding:EmbeddingSettings) -> Embeddings:
    """
    创建Embeddings实例
    :param embedding:
    :return:
    """
    return init_embeddings(model=embedding.model_name, base_url=embedding.base_url)