"""
Embedding 服务 - 将文本转换为向量

使用 ChromaDB 内置的 embedding 函数，支持：
1. OpenAI API (text-embedding-ada-002, text-embedding-3-small, etc.)
2. 本地模型 (sentence-transformers)
"""
import logging
from typing import List, Optional, Any
from config import get_settings

logger = logging.getLogger(__name__)


def create_embedding_function(
    model_name: Optional[str] = None,
    api_key: Optional[str] = None,
    api_base: Optional[str] = None,
) -> Any:
    """
    创建 ChromaDB 兼容的 Embedding 函数

    直接使用 ChromaDB 内置的 embedding 函数实现

    Args:
        model_name: 模型名称，如果为None则使用配置中的默认值
        api_key: API密钥
        api_base: API基础URL

    Returns:
        ChromaDB兼容的embedding函数实例
    """
    settings = get_settings()

    if model_name is None:
        model_name = settings.embedding_model

    # 判断使用哪种embedding函数
    if model_name.startswith("text-embedding-"):
        # OpenAI 模型 - 使用 ChromaDB 内置的实现
        from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction

        # 优先使用 RAG 专用的 API 配置
        if api_key is None:
            # 先尝试从 RAG 配置获取，再回退到 LLM 配置
            api_key = getattr(settings, 'api_key_rag', None) or getattr(settings, 'api_key', None)
        if api_base is None:
            # 先尝试从 RAG 配置获取，再回退到 LLM 配置
            api_base = getattr(settings, 'api_base_rag', None) or getattr(settings, 'api_base', None)

        logger.info(f"Using OpenAI embedding model: {model_name}")
        if api_base:
            # 只显示域名，不暴露完整API key
            from urllib.parse import urlparse
            domain = urlparse(api_base).netloc or api_base
            logger.info(f"  API Base: {domain}")

        # 使用 ChromaDB 内置的 OpenAIEmbeddingFunction
        # 它正确实现了所有 ChromaDB 需要的接口
        return OpenAIEmbeddingFunction(
            api_key=api_key or "dummy",  # ChromaDB 需要 api_key 参数
            model_name=model_name,
            api_base=api_base,  # 支持 OpenAI 兼容的第三方 API
        )

    else:
        # 本地模型 - 使用 ChromaDB 内置的实现
        from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

        logger.info(f"Using local embedding model: {model_name}")

        # 使用 ChromaDB 内置的 SentenceTransformerEmbeddingFunction
        return SentenceTransformerEmbeddingFunction(
            model_name=model_name
        )


__all__ = [
    "create_embedding_function",
]
