"""
相似度检索器 - 从向量库中检索相关代码块

根据查询返回最相似的代码块
"""
import os
import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
import chromadb
from chromadb.config import Settings
from config import get_settings
from .embedding import create_embedding_function
from .embeddings import EmbeddingService

logger = logging.getLogger(__name__)


@dataclass
class RetrievalResult:
    """检索结果"""
    chunk_id: str
    content: str
    file_path: str
    start_line: int
    end_line: int
    language: str
    score: float

    def __str__(self):
        return f"[{self.file_path}:{self.start_line}] (score={self.score:.2f})"


class CodeRetriever:
    """代码检索器"""

    def __init__(
        self,
        collection_name: str = "code_index",
        persist_directory: str = None,
        embedding_function: Optional[Any] = None,
        embedding_service: Optional[EmbeddingService] = None,
    ):
        """
        初始化代码检索器


        Args:
            collection_name: 集合名称
            persist_directory: ChromaDB 持久化目录
            embedding_function: 可选的自定义embedding函数（已弃用，保留兼容性）
            embedding_service: EmbeddingService 实例（用于手动 embedding 查询文本）
        """
        settings = get_settings()
        self.collection_name = collection_name
        self.persist_directory = persist_directory or settings.chroma_persist_dir
        self.embedding_service = embedding_service
        self._use_manual_embedding = False  # 是否使用手动 embedding

        # 初始化 ChromaDB 客户端
        self.client = chromadb.PersistentClient(
            path=self.persist_directory,
            settings=Settings(anonymized_telemetry=False)
        )

        # 获取集合
        try:
            # 先尝试不传入 embedding_function（支持手动 embedding 的集合）
            try:
                self.collection = self.client.get_collection(name=self.collection_name)
                # 检查是否是手动 embedding 的集合
                metadata = self.collection.metadata or {}
                if metadata.get('manual_embedding') == 'true':
                    self._use_manual_embedding = True
                    logger.info(f"Using manual embedding for collection: {self.collection_name}")

                    # 如果没有提供 embedding_service，创建一个
                    if self.embedding_service is None:
                        self.embedding_service = EmbeddingService()
                    logger.info(f"CodeRetriever initialized with manual embedding: {self.collection_name}")
                else:
                    # 非手动 embedding，需要传入 embedding_function
                    if embedding_function is None:
                        embedding_function = create_embedding_function()
                    self.collection = self.client.get_collection(
                        name=self.collection_name,
                        embedding_function=embedding_function
                    )
                    logger.info(f"CodeRetriever initialized with auto embedding: {self.collection_name}")
            except Exception:
                # 降级：尝试使用 embedding_function
                if embedding_function is None:
                    embedding_function = create_embedding_function()
                self.collection = self.client.get_collection(
                    name=self.collection_name,
                    embedding_function=embedding_function
                )
                logger.info(f"CodeRetriever initialized with embedding_function: {self.collection_name}")

            # 检查embedding模型兼容性
            stored_embedding_model = (self.collection.metadata or {}).get('embedding_model', 'legacy_default')
            current_embedding_model = getattr(settings, 'embedding_model', 'unknown')

            if stored_embedding_model != current_embedding_model:
                logger.warning(
                    f"Embedding model mismatch! Index was built with '{stored_embedding_model}' "
                    f"but current config uses '{current_embedding_model}'. "
                    f"Results may be inaccurate. Consider re-indexing the project."
                )

        except Exception as e:
            logger.warning(f"Collection '{self.collection_name}' not found: {e}")
            self.collection = None

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
    ) -> List[RetrievalResult]:
        """
        检索相关代码块

        Args:
            query: 查询文本
            top_k: 返回结果数量

        Returns:
            检索结果列表
        """
        if not self.collection:
            logger.warning("No collection available for retrieval")
            return []

        try:
            # 根据集合类型选择查询方式
            if self._use_manual_embedding:
                # 手动 embedding：先对查询文本进行 embedding，然后使用 query_embeddings
                if not self.embedding_service:
                    logger.error("Embedding service not available for manual embedding collection")
                    return []

                query_embedding = self.embedding_service.embed(query)
                results = self.collection.query(
                    query_embeddings=[query_embedding],
                    n_results=top_k
                )
            else:
                # 自动 embedding：使用 query_texts
                results = self.collection.query(
                    query_texts=[query],
                    n_results=top_k
                )

            # 解析结果
            retrievals = []
            for i in range(len(results['ids'][0])):
                result = RetrievalResult(
                    chunk_id=results['ids'][0][i],
                    content=results['documents'][0][i],
                    file_path=results['metadatas'][0][i].get('file_path', ''),
                    start_line=results['metadatas'][0][i].get('start_line', 0),
                    end_line=results['metadatas'][0][i].get('end_line', 0),
                    language=results['metadatas'][0][i].get('language', 'unknown'),
                    score=1.0 - results['distances'][0][i]  # 转换为相似度分数
                )
                retrievals.append(result)

            logger.info(f"Retrieved {len(retrievals)} results for query: {query[:50]}...")

            return retrievals

        except Exception as e:
            logger.error(f"Retrieval failed: {e}")
            return []

    def get_collection_count(self) -> int:
        """获取集合中的文档数量"""
        if not self.collection:
            return 0
        return self.collection.count()

    def close(self):
        """关闭 ChromaDB 客户端连接"""
        try:
            if hasattr(self, 'collection') and self.collection is not None:
                # 先释放集合引用
                self.collection = None

            if hasattr(self, 'client') and self.client is not None:
                # Windows 上需要显式调用 stop 来释放 SQLite 文件锁定
                if hasattr(self.client, 'stop'):
                    try:
                        self.client.stop()
                    except Exception:
                        pass
                # ChromaDB 会自动清理资源，但显式设置为 None 帮助 GC
                self.client = None

            logger.info("CodeRetriever connection closed")
        except Exception as e:
            logger.warning(f"Error closing CodeRetriever: {e}")

    def __del__(self):
        """析构函数，确保连接被关闭"""
        self.close()
