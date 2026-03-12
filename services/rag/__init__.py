"""
RAG 引擎模块

提供代码向量化、索引和语义搜索功能
"""
from .indexer import CodeIndexer
from .retriever import CodeRetriever, RetrievalResult
from .splitter import CodeSplitter
from .embedding import create_embedding_function
from .embeddings import EmbeddingService, EmbeddingResult

__all__ = [
    "CodeIndexer",
    "CodeRetriever",
    "CodeSplitter",
    "RetrievalResult",
    "create_embedding_function",
    "EmbeddingService",
    "EmbeddingResult",
    "RAGIndexer",  # 别名
]

# 别名
RAGIndexer = CodeIndexer