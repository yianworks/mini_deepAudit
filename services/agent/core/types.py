"""
Agent 核心类型定义

参照: backend\app\services\agent\agents\base.py
"""
from enum import Enum


class AgentType(str, Enum):
    """Agent 类型枚举

    参照 backend\app\services\agent\agents\base.py:30-36
    """
    ORCHESTRATOR = "orchestrator"
    RECON = "recon"
    ANALYSIS = "analysis"
    VERIFICATION = "verification"
    DATAFLOW_VERIFIER = "verification"  # 别名，保持兼容


class AgentPattern(str, Enum):
    """Agent 运行模式

    参照 backend\app\services\agent\agents\base.py:38-42
    """
    REACT = "react"
    PLAN_AND_EXECUTE = "plan_execute"


# Agent 类型与输出格式的映射
AGENT_OUTPUT_FORMATS = {
    AgentType.RECON: {
        "required_fields": ["tech_stack", "entry_points", "project_structure", "high_risk_areas"],
        "forbidden_fields": ["findings", "verdict"],
    },
    AgentType.ANALYSIS: {
        "required_fields": ["findings"],
        "forbidden_fields": ["tech_stack", "verdict"],
    },
    AgentType.VERIFICATION: {
        "required_fields": ["verdict", "dataflow_path", "confidence"],
        "forbidden_fields": ["tech_stack"],
    },
    AgentType.ORCHESTRATOR: {
        "required_fields": ["summary", "statistics"],
        "forbidden_fields": [],
    },
}


def get_required_fields(agent_type: AgentType) -> list:
    """获取 Agent 类型所需的输出字段"""
    return AGENT_OUTPUT_FORMATS.get(agent_type, {}).get("required_fields", [])


def get_forbidden_fields(agent_type: AgentType) -> list:
    """获取 Agent 类型禁止的输出字段"""
    return AGENT_OUTPUT_FORMATS.get(agent_type, {}).get("forbidden_fields", [])


__all__ = [
    "AgentType",
    "AgentPattern",
    "AGENT_OUTPUT_FORMATS",
    "get_required_fields",
    "get_forbidden_fields",
]