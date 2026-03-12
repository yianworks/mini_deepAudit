"""
知识库查询工具

提供漏洞规则查询功能
"""
import logging
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from .base import AgentTool, ToolResult

logger = logging.getLogger(__name__)


# ============================================================================
# 输入 Schema
# ============================================================================

class GetVulnRulesInput(BaseModel):
    """获取漏洞规则输入参数"""
    vuln_type: str = Field(
        description="漏洞类型 (sql_injection, xss, command_injection, path_traversal, auth, ssrf)"
    )
    language: Optional[str] = Field(
        default=None,
        description="可选，编程语言 (python, javascript, java, php, go)"
    )


class GetSinkPatternsInput(BaseModel):
    """获取 Sink 模式输入参数"""
    vuln_type: str = Field(description="漏洞类型")
    language: Optional[str] = Field(default=None, description="编程语言")


class GetSanitizerPatternsInput(BaseModel):
    """获取 Sanitizer 模式输入参数"""
    vuln_type: str = Field(description="漏洞类型")
    language: Optional[str] = Field(default=None, description="编程语言")


class GetSourcePatternsInput(BaseModel):
    """获取 Source 模式输入参数"""
    vuln_type: str = Field(description="漏洞类型")
    language: Optional[str] = Field(default=None, description="编程语言")


# ============================================================================
# 知识库查询工具
# ============================================================================

class KnowledgeQueryTool(AgentTool):
    """知识库查询工具"""

    def __init__(self, knowledge_base_path: Optional[str] = None):
        """
        初始化知识库查询工具

        Args:
            knowledge_base_path: 知识库路径（可选，用于动态加载）
        """
        super().__init__()
        self._knowledge_base_path = knowledge_base_path

        # 预加载的规则缓存
        self._rules_cache: Dict[str, str] = {}

    @property
    def name(self) -> str:
        return "get_vuln_rules"

    @property
    def description(self) -> str:
        return """获取漏洞验证规则。

使用场景:
- 查询特定漏洞类型的验证规则
- 获取污点来源定义
- 获取危险函数列表
- 获取有效过滤器信息

Args:
    vuln_type: 漏洞类型
      - sql_injection: SQL 注入
      - xss: 跨站脚本
      - command_injection: 命令注入
      - path_traversal: 路径遍历
      - auth: 认证绕过
      - ssrf: 服务端请求伪造

    language: 可选，编程语言
      - python
      - javascript / typescript
      - java
      - php
      - go

返回:
  验证规则文档，包含：
  - 污点来源: 不可信数据从哪里进入
  - 危险函数: 最终在哪里的危险操作中使用
  - 有效过滤器: 中间是否有有效的清洗/类型转换
  - 验证决策树: 如何判断是否为真实漏洞

示例:
  Action: get_vuln_rules
  Action Input: {"vuln_type": "sql_injection", "language": "python"}
"""

    @property
    def args_schema(self):
        return GetVulnRulesInput

    async def _execute(
        self,
        vuln_type: str,
        language: Optional[str] = None,
        **kwargs
    ) -> ToolResult:
        """执行查询"""
        try:
            # 动态导入以避免循环导入
            from ..knowledge.vulnerabilities import get_vulnerability_rules

            # 获取规则
            rules = get_vulnerability_rules(vuln_type, language)

            if not rules:
                return ToolResult(
                    success=False,
                    error=f"未找到漏洞类型 '{vuln_type}' 的规则"
                    + (f" (语言: {language})" if language else "")
                )

            # 格式化输出
            output_parts = [
                f"## {vuln_type.upper()} 验证规则",
                "",
            ]

            if language:
                output_parts.append(f"**语言**: {language}")
                output_parts.append("")

            output_parts.append(rules)

            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    "vuln_type": vuln_type,
                    "language": language,
                }
            )

        except Exception as e:
            logger.error(f"get_vuln_rules error: {e}")
            return ToolResult(
                success=False,
                error=f"查询漏洞规则失败: {str(e)}"
            )


class GetSinkPatternsTool(AgentTool):
    """获取 Sink 模式工具"""

    def __init__(self):
        super().__init__()

    @property
    def name(self) -> str:
        return "get_sink_patterns"

    @property
    def description(self) -> str:
        return """获取特定漏洞类型的危险函数。

返回该漏洞类型对应的危险函数列表，
用于确认代码中是否存在危险操作。

Args:
    vuln_type: 漏洞类型 (sql_injection, xss, command_injection 等)
    language: 可选，编程语言

示例:
  Action: get_sink_patterns
  Action Input: {"vuln_type": "sql_injection", "language": "python"}
"""

    @property
    def args_schema(self):
        return GetSinkPatternsInput

    async def _execute(
        self,
        vuln_type: str,
        language: Optional[str] = None,
        **kwargs
    ) -> ToolResult:
        """执行查询"""
        try:
            from ..knowledge.vulnerabilities import get_vulnerability_patterns

            patterns = get_vulnerability_patterns(vuln_type, language)
            sinks = patterns.get("sinks", [])

            if not sinks:
                return ToolResult(
                    success=False,
                    error=f"未找到 {vuln_type} 的 Sink 模式"
                )

            output_parts = [
                f"## {vuln_type.upper()} 危险函数",
                "",
                "以下函数/方法可能导致该漏洞：",
                "",
            ]

            for i, sink in enumerate(sinks[:20], 1):
                output_parts.append(f"{i}. {sink}")

            if len(sinks) > 20:
                output_parts.append(f"\n... 还有 {len(sinks) - 20} 个")

            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    "vuln_type": vuln_type,
                    "language": language,
                    "sink_count": len(sinks),
                }
            )

        except Exception as e:
            logger.error(f"get_sink_patterns error: {e}")
            return ToolResult(
                success=False,
                error=f"查询 Sink 模式失败: {str(e)}"
            )


class GetSanitizerPatternsTool(AgentTool):
    """获取 Sanitizer 模式工具"""

    def __init__(self):
        super().__init__()

    @property
    def name(self) -> str:
        return "get_sanitizer_patterns"

    @property
    def description(self) -> str:
        return """获取特定漏洞类型的有效过滤器。

返回可以防止该漏洞的函数/方法列表。

Args:
    vuln_type: 漏洞类型 (sql_injection, xss, command_injection 等)
    language: 可选，编程语言

示例:
  Action: get_sanitizer_patterns
  Action Input: {"vuln_type": "sql_injection", "language": "python"}
"""

    @property
    def args_schema(self):
        return GetSanitizerPatternsInput

    async def _execute(
        self,
        vuln_type: str,
        language: Optional[str] = None,
        **kwargs
    ) -> ToolResult:
        """执行查询"""
        try:
            from ..knowledge.vulnerabilities import get_vulnerability_patterns

            patterns = get_vulnerability_patterns(vuln_type, language)
            sanitizers = patterns.get("sanitizers", [])

            if not sanitizers:
                return ToolResult(
                    success=True,
                    data=f"## {vuln_type.upper()} 有效过滤器\n\n未找到特定的过滤器模式。\n\n常见防护方法包括：\n- 输入验证\n- 输出编码\n- 参数化查询\n- 使用框架提供的安全API",
                    metadata={
                        "vuln_type": vuln_type,
                        "language": language,
                    }
                )

            output_parts = [
                f"## {vuln_type.upper()} 有效过滤器",
                "",
                "以下函数/方法可以防止该漏洞：",
                "",
            ]

            for i, sanitizer in enumerate(sanitizers[:20], 1):
                output_parts.append(f"{i}. {sanitizer}")

            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    "vuln_type": vuln_type,
                    "language": language,
                    "sanitizer_count": len(sanitizers),
                }
            )

        except Exception as e:
            logger.error(f"get_sanitizer_patterns error: {e}")
            return ToolResult(
                success=False,
                error=f"查询 Sanitizer 模式失败: {str(e)}"
            )


class GetSourcePatternsTool(AgentTool):
    """获取 Source 模式工具"""

    def __init__(self):
        super().__init__()

    @property
    def name(self) -> str:
        return "get_source_patterns"

    @property
    def description(self) -> str:
        return """获取特定漏洞类型的污点来源。

返回该漏洞类型的不可信数据来源，
用于识别用户输入进入点。

Args:
    vuln_type: 漏洞类型
    language: 可选，编程语言

示例:
  Action: get_source_patterns
  Action Input: {"vuln_type": "xss", "language": "python"}
"""

    @property
    def args_schema(self):
        return GetSourcePatternsInput

    async def _execute(
        self,
        vuln_type: str,
        language: Optional[str] = None,
        **kwargs
    ) -> ToolResult:
        """执行查询"""
        try:
            from ..knowledge.vulnerabilities import get_vulnerability_patterns

            patterns = get_vulnerability_patterns(vuln_type, language)
            sources = patterns.get("sources", [])

            if not sources:
                return ToolResult(
                    success=False,
                    error=f"未找到 {vuln_type} 的 Source 模式"
                )

            output_parts = [
                f"## {vuln_type.upper()} 污点来源",
                "",
                "以下位置可能引入不可信数据：",
                "",
            ]

            for i, source in enumerate(sources[:20], 1):
                output_parts.append(f"{i}. {source}")

            if len(sources) > 20:
                output_parts.append(f"\n... 还有 {len(sources) - 20} 个")

            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    "vuln_type": vuln_type,
                    "language": language,
                    "source_count": len(sources),
                }
            )

        except Exception as e:
            logger.error(f"get_source_patterns error: {e}")
            return ToolResult(
                success=False,
                error=f"查询 Source 模式失败: {str(e)}"
            )


# ============================================================================
# 工厂函数
# ============================================================================

def create_knowledge_tools(
    knowledge_base_path: Optional[str] = None,
) -> Dict[str, AgentTool]:
    """
    创建所有知识库查询工具

    Args:
        knowledge_base_path: 知识库路径（可选）

    Returns:
        工具字典
    """
    tools = {}

    tools["get_vuln_rules"] = KnowledgeQueryTool(knowledge_base_path)
    tools["get_sink_patterns"] = GetSinkPatternsTool()
    tools["get_sanitizer_patterns"] = GetSanitizerPatternsTool()
    tools["get_source_patterns"] = GetSourcePatternsTool()

    return tools


__all__ = [
    # 工具类
    "KnowledgeQueryTool",
    "GetSinkPatternsTool",
    "GetSanitizerPatternsTool",
    "GetSourcePatternsTool",
    # 工厂函数
    "create_knowledge_tools",
]