"""
系统提示词模块

导出所有 Agent 的系统提示词
"""
from .system_prompts import (
    # 核心原则
    CORE_SECURITY_PRINCIPLES,
    # Agent 提示词
    RECON_AGENT_PROMPT,
    ANALYSIS_AGENT_PROMPT,
    VERIFICATION_AGENT_PROMPT,
    ORCHESTRATOR_AGENT_PROMPT,
    # 工具指南
    TOOL_USAGE_GUIDE,
    # 构建函数
    build_recon_prompt,
    build_analysis_prompt,
    build_verification_prompt,
    build_orchestrator_prompt,
)

__all__ = [
    # 核心原则
    "CORE_SECURITY_PRINCIPLES",
    # Agent 提示词
    "RECON_AGENT_PROMPT",
    "ANALYSIS_AGENT_PROMPT",
    "VERIFICATION_AGENT_PROMPT",
    "ORCHESTRATOR_AGENT_PROMPT",
    # 工具指南
    "TOOL_USAGE_GUIDE",
    # 构建函数
    "build_recon_prompt",
    "build_analysis_prompt",
    "build_verification_prompt",
    "build_orchestrator_prompt",
]
