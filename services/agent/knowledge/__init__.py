"""
知识模块导出

提供漏洞知识库和框架安全知识
"""
from .base import (
    KnowledgeCategory,
    KnowledgeDocument,
    VulnerabilityPattern,
    FrameworkSecurityRule,
)

# 导出子模块
from . import vulnerabilities
from . import frameworks


__all__ = [
    # 基础类
    "KnowledgeCategory",
    "KnowledgeDocument",
    "VulnerabilityPattern",
    "FrameworkSecurityRule",
    # 子模块
    "vulnerabilities",
    "frameworks",
]