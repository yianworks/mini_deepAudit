"""
Agent 核心模块

导出状态管理、上下文管理和任务交接相关的核心类
"""
from .state import (
    AgentState,
    AgentStatus,
    TaskHandoff,
    Finding,
    _generate_agent_id,
)
from .context import (
    Message,
    ContextWindow,
    TokenCounter,
    ContextManager,
    ContextWindowBuilder,
)

__all__ = [
    # 状态管理
    "AgentState",
    "AgentStatus",
    "TaskHandoff",
    "Finding",
    "_generate_agent_id",
    # 上下文管理
    "Message",
    "ContextWindow",
    "TokenCounter",
    "ContextManager",
    "ContextWindowBuilder",
]
