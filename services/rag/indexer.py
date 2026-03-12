"""
向量索引器 - 将代码块向量化并存入 ChromaDB

核心改进：
1. 手动控制 embedding 过程，防止 Token 超限
2. 使用 EmbeddingService 进行批量 embedding，自动截断文本
3. 预生成 embeddings 后再传给 ChromaDB
"""
import os
import logging
from typing import List, Dict, Any, Optional
import chromadb
from chromadb.config import Settings as ChromaSettings

from config import get_settings
from .splitter import CodeSplitter
from .embeddings import EmbeddingService

logger = logging.getLogger(__name__)


class CodeIndexer:
    """
    代码向量索引器（同步版本）

    改进：手动控制 embedding 过程，防止 Token 超限
    """

    def __init__(
        self,
        collection_name: str = "code_index",
        persist_directory: str = None,
        embedding_service: Optional[EmbeddingService] = None,
        batch_size: int = 100,
    ):
        """
        初始化代码索引器

        Args:
            collection_name: 集合名称
            persist_directory: ChromaDB 持久化目录
            embedding_service: 可选的 EmbeddingService 实例
            batch_size: 批量 embedding 大小
        """
        settings = get_settings()
        self.collection_name = collection_name
        self.persist_directory = persist_directory or settings.chroma_persist_dir
        self.batch_size = batch_size

        # 确保持久化目录存在
        os.makedirs(self.persist_directory, exist_ok=True)

        # 初始化 ChromaDB 客户端（不传入 embedding_function！）
        self.client = chromadb.PersistentClient(
            path=self.persist_directory,
            settings=ChromaSettings(anonymized_telemetry=False)
        )

        # 创建或获取集合（不使用 embedding_function）
        self.collection = self._get_or_create_collection()

        # 创建 EmbeddingService
        if embedding_service is None:
            embedding_service = EmbeddingService(batch_size=batch_size)
        self.embedding_service = embedding_service

        self.splitter = CodeSplitter()

        logger.info(f"CodeIndexer initialized with collection: {self.collection_name}")
        logger.info(f"  - Manual embedding control enabled")
        logger.info(f"  - Batch size: {self.batch_size}")
        logger.info(f"  - Embedding dimension: {self.embedding_service.dimension}")

    def _get_or_create_collection(self):
        """获取或创建集合（不使用 embedding_function）"""
        try:
            # 检查是否已存在
            existing_collection = self.client.get_collection(name=self.collection_name)
            logger.info(f"Found existing collection '{self.collection_name}'")
            return existing_collection
        except Exception:
            # 创建新集合（关键：不传入 embedding_function！）
            collection = self.client.create_collection(
                name=self.collection_name,
                metadata={
                    "description": "Code chunks for semantic search",
                    "embedding_model": get_settings().embedding_model,
                    "manual_embedding": "true",  # 标记使用手动 embedding
                }
            )
            logger.info(f"Created new collection '{self.collection_name}'")
            return collection

    def index_files(
        self,
        files: List[str],
        batch_size: int = None,
    ) -> None:
        """
        索引多个文件（同步版本）

        Args:
            files: 文件路径列表
            batch_size: 批量处理大小（覆盖初始化时的值）
        """
        if batch_size is None:
            batch_size = self.batch_size

        logger.info(f"Indexing {len(files)} files...")

        all_chunks = []

        # 收集所有代码块
        for file_path in files:
            chunks = self.splitter.split_file(file_path)
            all_chunks.extend(chunks)

        logger.info(f"Collected {len(all_chunks)} chunks")

        if not all_chunks:
            logger.warning("No chunks to index")
            return

        # 使用新的 _index_chunks 方法（手动 embedding 控制）
        self._index_chunks(all_chunks, batch_size)

        logger.info(f"Indexing complete: {len(all_chunks)} chunks indexed")

    def _index_chunks(
        self,
        chunks: List[Dict[str, Any]],
        batch_size: int,
    ) -> None:
        """
        索引代码块（手动控制 embedding）

        核心改进：
        1. 先手动生成 embeddings
        2. 再传入 ChromaDB

        Args:
            chunks: 代码块列表
            batch_size: 批量处理大小
        """
        if not chunks:
            return

        # 第 1 步：准备嵌入文本
        texts = [chunk["content"] for chunk in chunks]

        logger.info(f"Generating embeddings for {len(texts)} chunks...")

        # 第 2 步：批量嵌入（关键：手动控制！）
        # EmbeddingService 会自动：
        # - 截断过长的文本（max_length=8191）
        # - 分批调用 API
        import sys
        last_progress = -1
        def progress_callback(processed, total):
            nonlocal last_progress
            # 计算百分比
            percent = int(processed / total * 100) if total > 0 else 0
            # 每增加 1% 或每 100 个输出一次
            if percent > last_progress or (processed - last_progress * total / 100 >= 100):
                last_progress = percent
                # 同时输出到日志和控制台
                msg = f"  Embedding progress: {processed}/{total} ({percent}%)"
                logger.info(msg)
                print(f"\r  📊 索引进度: {processed}/{total} ({percent}%)", end='', file=sys.stdout, flush=True)

        embeddings = self.embedding_service.embed_batch(
            texts,
            batch_size=batch_size,
            progress_callback=progress_callback,
        )

        # embedding 完成后输出换行
        print()  # 换行

        logger.info(f"Generated {len(embeddings)} embeddings")

        # 第 3 步：准备数据
        ids = [chunk["chunk_id"] for chunk in chunks]
        documents = [chunk["content"] for chunk in chunks]
        metadatas = []
        for chunk in chunks:
            metadata = {
                "file_path": chunk["file_path"],
                "start_line": chunk["start_line"],
                "end_line": chunk["end_line"],
                "language": chunk["language"],
            }
            # 合并额外的 metadata
            if "metadata" in chunk:
                metadata.update(chunk["metadata"])
            metadatas.append(metadata)

        # 第 4 步：批量插入到 ChromaDB（传入预生成的 embeddings）
        logger.info(f"Adding {len(chunks)} chunks to ChromaDB...")

        # 分批插入（ChromaDB 有批量限制）
        chroma_batch_size = 500
        for i in range(0, len(ids), chroma_batch_size):
            batch_ids = ids[i:i + chroma_batch_size]
            batch_embeddings = embeddings[i:i + chroma_batch_size]
            batch_documents = documents[i:i + chroma_batch_size]
            batch_metadatas = metadatas[i:i + chroma_batch_size]

            # 关键：传入 embeddings 参数，让 ChromaDB 不再自动调用 embedding API
            self.collection.add(
                ids=batch_ids,
                embeddings=batch_embeddings,  # 预生成的 embeddings
                documents=batch_documents,
                metadatas=batch_metadatas
            )

            batch_num = i // chroma_batch_size + 1
            total_batches = (len(ids) + chroma_batch_size - 1) // chroma_batch_size
            logger.info(f"  Inserted batch {batch_num}/{total_batches}")

        logger.info(f"Successfully indexed {len(chunks)} chunks")

    def get_chunk_count(self) -> int:
        """获取已索引的代码块数量"""
        return self.collection.count()

    def clear(self) -> None:
        """清空索引"""
        # 删除并重新创建集合
        self.client.delete_collection(self.collection_name)
        self.collection = self.client.create_collection(
            name=self.collection_name,
            metadata={"description": "Code chunks for semantic search"}
        )
        logger.info("Index cleared")
