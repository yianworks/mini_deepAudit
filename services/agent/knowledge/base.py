"""
知识模块基础定义

定义知识文档的数据结构和类别
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class KnowledgeCategory(Enum):
    """知识类别"""
    VULNERABILITY = "vulnerability"      # 漏洞类型
    FRAMEWORK = "framework"              # 框架安全
    BEST_PRACTICE = "best_practice"      # 最佳实践
    REMEDIATION = "remediation"          # 修复建议
    CODE_PATTERN = "code_pattern"        # 代码模式
    COMPLIANCE = "compliance"            # 合规要求


@dataclass
class KnowledgeDocument:
    """知识文档

    参考主项目 backend/app/services/agent/knowledge/base.py
    支持多语言的漏洞规则和框架安全知识
    """
    id: str
    title: str
    content: str
    category: KnowledgeCategory
    tags: List[str] = field(default_factory=list)
    severity: Optional[str] = None
    cwe_ids: List[str] = field(default_factory=list)
    owasp_ids: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    # 新增字段：支持的语言
    languages: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "id": self.id,
            "title": self.title,
            "content": self.content,
            "category": self.category.value,
            "tags": self.tags,
            "severity": self.severity,
            "cwe_ids": self.cwe_ids,
            "owasp_ids": self.owasp_ids,
            "metadata": self.metadata,
            "languages": self.languages,
        }

    def to_embedding_text(self) -> str:
        """生成用于嵌入的文本"""
        parts = [
            f"Title: {self.title}",
            f"Category: {self.category.value}",
        ]
        if self.tags:
            parts.append(f"Tags: {', '.join(self.tags)}")
        if self.languages:
            parts.append(f"Languages: {', '.join(self.languages)}")
        if self.cwe_ids:
            parts.append(f"CWE: {', '.join(self.cwe_ids)}")
        if self.owasp_ids:
            parts.append(f"OWASP: {', '.join(self.owasp_ids)}")
        parts.append(f"Content: {self.content}")
        return "\n".join(parts)

    def matches_language(self, language: str) -> bool:
        """检查文档是否匹配指定语言"""
        if not self.languages:
            return True  # 如果没有指定语言，则匹配所有语言
        return language.lower() in [lang.lower() for lang in self.languages]

    def matches_severity(self, severity: str) -> bool:
        """检查文档是否匹配指定严重程度"""
        if not self.severity:
            return True
        return self.severity.lower() == severity.lower()


@dataclass
class VulnerabilityPattern:
    """漏洞模式定义

    用于定义特定漏洞类型的检测模式
    """
    vuln_type: str
    sources: List[str] = field(default_factory=list)    # 污点来源
    sinks: List[str] = field(default_factory=list)      # 危险函数
    sanitizers: List[Dict[str, str]] = field(default_factory=list)  # 过滤器
    languages: List[str] = field(default_factory=list)

    def add_source(self, pattern: str) -> None:
        """添加污点来源模式"""
        if pattern not in self.sources:
            self.sources.append(pattern)

    def add_sink(self, pattern: str) -> None:
        """添加危险函数模式"""
        if pattern not in self.sinks:
            self.sinks.append(pattern)

    def add_sanitizer(self, pattern: str, effective_for: str) -> None:
        """添加过滤器"""
        sanitizer = {"pattern": pattern, "effective_for": effective_for}
        if sanitizer not in self.sanitizers:
            self.sanitizers.append(sanitizer)

    def has_language(self, language: str) -> bool:
        """检查是否支持指定语言"""
        return language.lower() in [lang.lower() for lang in self.languages]


@dataclass
class FrameworkSecurityRule:
    """框架安全规则

    定义特定框架的安全最佳实践
    """
    framework: str
    language: str
    patterns: List[str] = field(default_factory=list)    # 危险模式
    safe_alternatives: List[str] = field(default_factory=list)  # 安全替代
    config_checks: List[str] = field(default_factory=list)  # 配置检查


__all__ = [
    "KnowledgeCategory",
    "KnowledgeDocument",
    "VulnerabilityPattern",
    "FrameworkSecurityRule",
]