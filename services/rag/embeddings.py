"""
Embedding 服务 - 将文本转换为向量

支持手动控制批量大小和文本截断，防止 Token 超限错误
"""
import logging
import hashlib
import time
from typing import List, Optional, Dict, Any
from dataclasses import dataclass
from abc import ABC, abstractmethod

import requests
import tiktoken
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type
)

from config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class EmbeddingResult:
    """嵌入结果"""
    embedding: List[float]
    tokens_used: int
    model: str


class EmbeddingProvider(ABC):
    """嵌入提供商基类"""

    @abstractmethod
    def embed_text(self, text: str) -> EmbeddingResult:
        """嵌入单个文本"""
        pass

    @abstractmethod
    def embed_texts(self, texts: List[str]) -> List[EmbeddingResult]:
        """批量嵌入文本"""
        pass

    @property
    @abstractmethod
    def dimension(self) -> int:
        """嵌入向量维度"""
        pass


class OpenAIEmbedding(EmbeddingProvider):
    """OpenAI 嵌入服务（同步版本）"""

    MODELS = {
        "text-embedding-3-small": 1536,
        "text-embedding-3-large": 3072,
        "text-embedding-ada-002": 1536,
    }

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: str = "text-embedding-ada-002",
    ):
        settings = get_settings()
        # 优先使用 RAG 专用配置
        self.api_key = api_key or settings.api_key_rag or settings.api_key
        self.base_url = base_url or settings.api_base_rag or settings.api_base or "https://api.openai.com/v1"
        self.model = model
        self._dimension = self.MODELS.get(model, 1536)
        # 初始化 tiktoken encoder（按需加载）
        self._encoding = None

    def _get_encoding(self):
        """延迟加载 tiktoken encoder"""
        if self._encoding is None:
            try:
                self._encoding = tiktoken.encoding_for_model(self.model)
            except Exception:
                # 如果模型不支持，使用 cl100k_base（适用于大多数现代模型）
                self._encoding = tiktoken.get_encoding("cl100k_base")
        return self._encoding

    def _truncate_by_tokens(self, text: str, max_tokens: int = 8000) -> str:
        """
        按 token 数截断文本

        Args:
            text: 原始文本
            max_tokens: 最大 token 数（默认 8000，留有余量）

        Returns:
            截断后的文本
        """
        if not text:
            return text

        try:
            encoding = self._get_encoding()
            # 编码为 tokens
            tokens = encoding.encode(text)

            # 如果 token 数量在限制内，直接返回
            if len(tokens) <= max_tokens:
                return text

            # 截断并解码回文本
            truncated_tokens = tokens[:max_tokens]
            return encoding.decode(truncated_tokens)

        except Exception as e:
            # 降级方案：按字符截断
            # 对于中文/混合代码，保守估计 1 字符 ≈ 2 tokens
            logger.warning(f"Token counting failed: {e}, using character-based fallback")
            safe_char_length = max_tokens * 2
            return text[:safe_char_length]

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_text(self, text: str) -> EmbeddingResult:
        results = self.embed_texts([text])
        return results[0]

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10)
    )
    def embed_texts(self, texts: List[str]) -> List[EmbeddingResult]:
        if not texts:
            return []

        # 关键修复：按 token 数截断文本，防止单次请求 Token 超限
        # 使用 8000 作为安全限制（留有余量，避免触发 8192 的硬限制）
        truncated_texts = [self._truncate_by_tokens(text, 8000) for text in texts]

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "model": self.model,
            "input": truncated_texts,
        }

        url = f"{self.base_url.rstrip('/')}/embeddings"

        try:
            response = requests.post(url, headers=headers, json=payload, timeout=60)
            response.raise_for_status()
            data = response.json()

            results = []
            for item in data.get("data", []):
                results.append(EmbeddingResult(
                    embedding=item["embedding"],
                    tokens_used=data.get("usage", {}).get("total_tokens", 0) // max(len(texts), 1),
                    model=self.model,
                ))

            return results
        except requests.HTTPError as e:
            logger.error(f"Embedding API error: {e.response.status_code} - {e.response.text}")
            raise
        except Exception as e:
            logger.error(f"Embedding failed: {e}")
            raise


class EmbeddingService:
    """
    嵌入服务（同步版本）

    核心特性：
    1. 手动控制批量大小，防止 Token 超限
    2. 自动截断过长的文本
    3. 支持缓存，减少重复调用
    """

    def __init__(
        self,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        cache_enabled: bool = True,
        batch_size: int = 500,
    ):
        """
        初始化嵌入服务

        Args:
            provider: 提供商 (目前只支持 openai)
            model: 模型名称
            api_key: API Key
            base_url: API Base URL
            cache_enabled: 是否启用缓存
            batch_size: 批量处理大小
        """
        settings = get_settings()

        self.cache_enabled = cache_enabled
        self._cache: Dict[str, List[float]] = {}
        self.batch_size = batch_size

        # 确定模型和配置
        self.provider = provider or "openai"
        self.model = model or settings.embedding_model
        self.api_key = api_key
        self.base_url = base_url

        # 创建提供商实例
        self._provider = self._create_provider()

        logger.info(f"Embedding service initialized: {self.provider}/{self.model}, dimension={self._provider.dimension}, batch_size={self.batch_size}")

    def _create_provider(self) -> EmbeddingProvider:
        """创建嵌入提供商实例"""
        if self.provider.lower() == "openai":
            return OpenAIEmbedding(
                api_key=self.api_key,
                base_url=self.base_url,
                model=self.model,
            )
        else:
            # 默认使用 OpenAI
            return OpenAIEmbedding(
                api_key=self.api_key,
                base_url=self.base_url,
                model=self.model,
            )

    @property
    def dimension(self) -> int:
        """嵌入向量维度"""
        return self._provider.dimension

    def _cache_key(self, text: str) -> str:
        """生成缓存键"""
        return hashlib.sha256(text.encode()).hexdigest()[:32]

    def embed(self, text: str) -> List[float]:
        """
        嵌入单个文本

        Args:
            text: 文本内容

        Returns:
            嵌入向量
        """
        if not text or not text.strip():
            return [0.0] * self.dimension

        # 检查缓存
        if self.cache_enabled:
            cache_key = self._cache_key(text)
            if cache_key in self._cache:
                return self._cache[cache_key]

        result = self._provider.embed_text(text)

        # 存入缓存
        if self.cache_enabled:
            self._cache[cache_key] = result.embedding

        return result.embedding

    def embed_batch(
        self,
        texts: List[str],
        batch_size: Optional[int] = None,
        progress_callback: Optional[callable] = None,
    ) -> List[List[float]]:
        """
        批量嵌入文本

        Args:
            texts: 文本列表
            batch_size: 批次大小（默认使用初始化时的值）
            progress_callback: 进度回调函数，接收 (processed, total) 参数

        Returns:
            嵌入向量列表
        """
        if not texts:
            return []

        if batch_size is None:
            batch_size = self.batch_size

        embeddings = []
        uncached_indices = []
        uncached_texts = []

        # 检查缓存
        for i, text in enumerate(texts):
            if not text or not text.strip():
                embeddings.append([0.0] * self.dimension)
                continue

            if self.cache_enabled:
                cache_key = self._cache_key(text)
                if cache_key in self._cache:
                    embeddings.append(self._cache[cache_key])
                    continue

            embeddings.append(None)  # 占位
            uncached_indices.append(i)
            uncached_texts.append(text)

        # 批量处理未缓存的文本
        if uncached_texts:
            total_batches = (len(uncached_texts) + batch_size - 1) // batch_size
            processed_batches = 0

            for i in range(0, len(uncached_texts), batch_size):
                batch = uncached_texts[i:i + batch_size]
                batch_indices = uncached_indices[i:i + batch_size]

                try:
                    results = self._provider.embed_texts(batch)

                    for idx, result in zip(batch_indices, results):
                        embeddings[idx] = result.embedding

                        # 存入缓存
                        if self.cache_enabled:
                            cache_key = self._cache_key(texts[idx])
                            self._cache[cache_key] = result.embedding

                except Exception as e:
                    # 失败时直接停止，避免存储垃圾数据
                    logger.error(f"Embedding failed at batch {processed_batches + 1}/{total_batches}: {e}")
                    logger.error(f"Failed batch contained {len(batch)} chunks, aborting index process")
                    raise  # 直接抛出异常，停止整个索引过程

                processed_batches += 1

                # 调用进度回调
                if progress_callback:
                    processed_count = min(i + batch_size, len(uncached_texts))
                    try:
                        progress_callback(processed_count, len(uncached_texts))
                    except Exception as e:
                        logger.warning(f"Progress callback error: {e}")

                # 快速优化：移除延迟（OpenAI embedding API 限制较宽松）
                # 如果遇到限流错误，可以恢复延迟：
                time.sleep(0.1)
                pass  # 延迟已移除，提高索引速度

        # 确保没有 None
        return [e if e is not None else [0.0] * self.dimension for e in embeddings]

    def clear_cache(self):
        """清空缓存"""
        self._cache.clear()

    @property
    def cache_size(self) -> int:
        """缓存大小"""
        return len(self._cache)


__all__ = [
    "EmbeddingService",
    "EmbeddingResult",
    "EmbeddingProvider",
    "OpenAIEmbedding",
]
