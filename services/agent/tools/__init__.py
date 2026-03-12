"""
Agent 工具模块

提供工具基类和工具注册中心
"""
from .base import (
    AgentTool,
    ToolResult,
    ToolRegistry,
    tool_registry,
)
from .file_tool import (
    ListFilesTool,
    ReadFileTool,
    create_file_tools,
)
from .rag_tool import (
    RagQueryTool,
    create_rag_tools,
)
from .knowledge_tool import (
    KnowledgeQueryTool,
    GetSinkPatternsTool,
    GetSanitizerPatternsTool,
    GetSourcePatternsTool,
    create_knowledge_tools,
)
from .dataflow_tool import (
    DataFlowAnalysisTool,
)


def create_dataflow_tools(llm_service):
    """
    创建数据流分析工具

    Args:
        llm_service: LLM 服务实例

    Returns:
        工具字典
    """
    return {
        "dataflow_analysis": DataFlowAnalysisTool(llm_service),
    }


__all__ = [
    # 基础类
    "AgentTool",
    "ToolResult",
    "ToolRegistry",
    "tool_registry",
    # 文件工具
    "ListFilesTool",
    "ReadFileTool",
    "create_file_tools",
    # RAG 工具
    "RagQueryTool",
    "create_rag_tools",
    # 知识库工具
    "KnowledgeQueryTool",
    "GetSinkPatternsTool",
    "GetSanitizerPatternsTool",
    "GetSourcePatternsTool",
    "create_knowledge_tools",
    # 数据流分析工具
    "DataFlowAnalysisTool",
    "create_dataflow_tools",
]
