"""
Mini-DeepAudit 配置管理

使用 Pydantic 进行配置验证，支持环境变量覆盖
"""
import os
from typing import Optional
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """应用配置"""

    # LLM 配置
    llm_provider: str = Field(default="sub2api", description="LLM 提供商")
    api_key: str = Field(default="y", description="API Key")
    api_base: Optional[str] = Field(default=None, description="API Base URL")
    model: str = Field(default="gpt-4", description="模型名称")
    temperature: float = Field(default=0.3, ge=0, le=2, description="温度参数")
    max_tokens: int = Field(default=2000, ge=1, le=128000, description="最大 token 数")

    # RAG 配置
    chunk_size: int = Field(default=500, ge=100, le=2000, description="代码块大小")
    chunk_overlap: int = Field(default=50, ge=0, le=500, description="代码块重叠大小")
    embedding_model: str = Field(default="text-embedding-ada-002", description="Embedding 模型")

    # RAG API 配置（用于embedding的专用API配置）
    api_key_rag: Optional[str] = Field(default=None, description="RAG Embedding API Key")
    api_base_rag: Optional[str] = Field(default=None, description="RAG Embedding API Base URL")

    # Agent 配置
    max_iterations: int = Field(default=10, ge=1, le=50, description="最大迭代次数")
    max_context_length: int = Field(default=8000, ge=1000, le=128000, description="最大上下文长度")

    # 路径配置
    chroma_persist_dir: str = Field(default="./chroma_db", description="ChromaDB 持久化目录")
    checkpoint_dir: str = Field(default="./checkpoints", description="检查点目录")
    log_file: str = Field(default="mini_deepaudit.log", description="日志文件")

    # 调试配置
    debug: bool = Field(default=False, description="调试模式")
    verbose: bool = Field(default=False, description="详细输出")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


# 全局配置实例
settings = Settings()


def get_settings() -> Settings:
    """获取配置实例"""
    return settings
