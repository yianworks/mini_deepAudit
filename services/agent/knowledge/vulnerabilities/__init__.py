"""
漏洞类型知识模块

包含各种漏洞类型的专业知识
"""
from typing import Dict, Optional

from .injection import SQL_INJECTION, NOSQL_INJECTION, COMMAND_INJECTION, CODE_INJECTION
from .xss import XSS_REFLECTED, XSS_STORED, XSS_DOM
from .auth import AUTH_BYPASS, IDOR, BROKEN_ACCESS_CONTROL
from .crypto import WEAK_CRYPTO, HARDCODED_SECRETS
from .ssrf import SSRF
from .deserialization import INSECURE_DESERIALIZATION
from .path_traversal import PATH_TRAVERSAL
from .xxe import XXE
from .race_condition import RACE_CONDITION
from .csrf import CSRF
from .business_logic import BUSINESS_LOGIC, RATE_LIMITING
from .open_redirect import OPEN_REDIRECT

# 所有漏洞知识文档
ALL_VULNERABILITY_DOCS = [
    # 注入类
    SQL_INJECTION,
    NOSQL_INJECTION,
    COMMAND_INJECTION,
    CODE_INJECTION,
    # XSS类
    XSS_REFLECTED,
    XSS_STORED,
    XSS_DOM,
    # 认证授权类
    AUTH_BYPASS,
    IDOR,
    BROKEN_ACCESS_CONTROL,
    # 加密类
    WEAK_CRYPTO,
    HARDCODED_SECRETS,
    # 请求伪造
    CSRF,
    SSRF,
    # 其他
    INSECURE_DESERIALIZATION,
    PATH_TRAVERSAL,
    XXE,
    RACE_CONDITION,
    BUSINESS_LOGIC,
    RATE_LIMITING,
    OPEN_REDIRECT,
]

# 漏洞类型映射
_VULNERABILITY_MAP: Dict[str, object] = {
    # 注入类
    "sql_injection": SQL_INJECTION,
    "sqli": SQL_INJECTION,
    "nosql_injection": NOSQL_INJECTION,
    "command_injection": COMMAND_INJECTION,
    "rce": COMMAND_INJECTION,
    "code_injection": CODE_INJECTION,
    # XSS类
    "xss": XSS_REFLECTED,
    "reflected_xss": XSS_REFLECTED,
    "stored_xss": XSS_STORED,
    "dom_xss": XSS_DOM,
    # 认证授权类
    "auth_bypass": AUTH_BYPASS,
    "auth": AUTH_BYPASS,
    "idor": IDOR,
    "broken_access_control": BROKEN_ACCESS_CONTROL,
    "access_control": BROKEN_ACCESS_CONTROL,
    # 加密类
    "weak_crypto": WEAK_CRYPTO,
    "crypto": WEAK_CRYPTO,
    "hardcoded_secrets": HARDCODED_SECRETS,
    "secrets": HARDCODED_SECRETS,
    # 请求伪造
    "csrf": CSRF,
    "ssrf": SSRF,
    # 其他
    "deserialization": INSECURE_DESERIALIZATION,
    "path_traversal": PATH_TRAVERSAL,
    "lfi": PATH_TRAVERSAL,
    "xxe": XXE,
    "race_condition": RACE_CONDITION,
    "race": RACE_CONDITION,
    "business_logic": BUSINESS_LOGIC,
    "rate_limiting": RATE_LIMITING,
    "open_redirect": OPEN_REDIRECT,
}


def get_vulnerability_rules(
    vuln_type: str,
    language: Optional[str] = None,
) -> Optional[str]:
    """
    获取漏洞规则文档内容

    Args:
        vuln_type: 漏洞类型
        language: 编程语言（可选）

    Returns:
        规则内容字符串，如果未找到返回 None
    """
    vuln_type = vuln_type.lower().replace("-", "_")
    doc = _VULNERABILITY_MAP.get(vuln_type)

    if doc is None:
        return None

    return doc.content


def get_vulnerability_patterns(
    vuln_type: str,
    language: Optional[str] = None,
) -> Dict[str, list]:
    """
    获取漏洞的 Source/Sink/Sanitizer 模式

    Args:
        vuln_type: 漏洞类型
        language: 编程语言（可选）

    Returns:
        包含 sources, sinks, sanitizers 的字典
    """
    doc_content = get_vulnerability_rules(vuln_type, language)

    if not doc_content:
        return {"sources": [], "sinks": [], "sanitizers": []}

    sources = []
    sinks = []
    sanitizers = []

    # 解析文档提取模式
    current_section = None
    for line in doc_content.split('\n'):
        line_stripped = line.strip()
        if '## 污点来源' in line or '## 污点来源 -' in line:
            current_section = 'sources'
        elif '## 危险函数' in line or '## 危险函数 -' in line or '## 危险汇' in line:
            current_section = 'sinks'
        elif '## 有效过滤器' in line or '## 安全实践' in line:
            current_section = 'sanitizers'
        elif line_stripped.startswith('```') or not line_stripped or line_stripped.startswith('#'):
            continue
        elif current_section == 'sources' and line_stripped:
            if '(' in line_stripped or '=' in line_stripped or 'request.' in line_stripped or '$_' in line_stripped:
                sources.append(line_stripped)
        elif current_section == 'sinks' and line_stripped:
            if '(' in line_stripped or '=' in line_stripped or '.' in line_stripped:
                sinks.append(line_stripped)
        elif current_section == 'sanitizers' and line_stripped:
            if 'int(' in line_stripped or 'escape' in line_stripped or 'sanitize' in line_stripped:
                sanitizers.append(line_stripped)

    return {
        "sources": sources,
        "sinks": sinks,
        "sanitizers": sanitizers,
    }


def list_vulnerability_types() -> list:
    """
    列出所有已知的漏洞类型

    Returns:
        漏洞类型列表
    """
    return sorted(_VULNERABILITY_MAP.keys())


def list_supported_languages() -> list:
    """
    列出所有支持的编程语言

    Returns:
        支持的语言列表
    """
    return [
        "python",
        "javascript",
        "typescript",
        "java",
        "php",
        "go",
        "csharp",
        "ruby",
    ]


__all__ = [
    "ALL_VULNERABILITY_DOCS",
    # 注入类
    "SQL_INJECTION",
    "NOSQL_INJECTION",
    "COMMAND_INJECTION",
    "CODE_INJECTION",
    # XSS类
    "XSS_REFLECTED",
    "XSS_STORED",
    "XSS_DOM",
    # 认证授权类
    "AUTH_BYPASS",
    "IDOR",
    "BROKEN_ACCESS_CONTROL",
    # 加密类
    "WEAK_CRYPTO",
    "HARDCODED_SECRETS",
    # 请求伪造
    "CSRF",
    "SSRF",
    # 其他
    "INSECURE_DESERIALIZATION",
    "PATH_TRAVERSAL",
    "XXE",
    "RACE_CONDITION",
    "BUSINESS_LOGIC",
    "RATE_LIMITING",
    "OPEN_REDIRECT",
    # 辅助函数
    "get_vulnerability_rules",
    "get_vulnerability_patterns",
    "list_vulnerability_types",
]
