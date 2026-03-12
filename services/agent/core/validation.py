"""
Agent 输出格式验证器

参照 backend\app\services\agent\agents\analysis.py 中的验证逻辑
"""
import logging
from typing import Any, Dict, List, Optional
from .types import AgentType, get_required_fields, get_forbidden_fields

logger = logging.getLogger(__name__)


class OutputValidator:
    """Agent 输出格式验证器"""

    @staticmethod
    def validate_final_answer(
        answer: Any,
        agent_type: AgentType,
        agent_name: str
    ) -> Dict[str, Any]:
        """
        验证 Final Answer 格式是否符合要求

        参照 backend\app\services\agent\agents\analysis.py:_parse_analysis_output

        Args:
            answer: 解析后的 Final Answer
            agent_type: Agent 类型
            agent_name: Agent 名称

        Returns:
            {
                "valid": bool,
                "error": str (if invalid),
                "data": Any (if valid)
            }
        """
        # 检查是否为字典
        if not isinstance(answer, dict):
            return {
                "valid": False,
                "error": (
                    f"[{agent_name}] Final Answer 必须是字典，"
                    f"实际类型: {type(answer).__name__}"
                ),
            }

        # 获取必需字段和禁止字段
        required_fields = get_required_fields(agent_type)
        forbidden_fields = get_forbidden_fields(agent_type)

        # 检查必需字段
        for field in required_fields:
            if field not in answer:
                return {
                    "valid": False,
                    "error": (
                        f"[{agent_name}] 缺少必需字段: {field}。"
                        f"必需字段: {required_fields}，"
                        f"实际字段: {list(answer.keys())}"
                    ),
                }

        # 检查禁止字段
        forbidden_found = [f for f in forbidden_fields if f in answer]
        if forbidden_found:
            return {
                "valid": False,
                "error": (
                    f"[{agent_name}] 包含禁止字段: {forbidden_found}。"
                    f"作为 {agent_type.value} Agent，你不应该输出这些字段。"
                ),
            }

        # 类型特定验证
        if agent_type == AgentType.ANALYSIS:
            return OutputValidator._validate_analysis_finding(answer, agent_name)
        elif agent_type == AgentType.RECON:
            return OutputValidator._validate_recon_result(answer, agent_name)
        elif agent_type == AgentType.VERIFICATION:
            return OutputValidator._validate_verification_result(answer, agent_name)

        return {"valid": True, "data": answer}

    @staticmethod
    def _validate_analysis_finding(answer: Dict, agent_name: str) -> Dict[str, Any]:
        """验证 AnalysisAgent 的 findings 格式"""
        findings = answer.get("findings", [])

        if not isinstance(findings, list):
            return {
                "valid": False,
                "error": f"[{agent_name}] findings 必须是列表，实际类型: {type(findings).__name__}",
            }

        # 验证每个 finding
        for i, finding in enumerate(findings):
            if not isinstance(finding, dict):
                return {
                    "valid": False,
                    "error": f"[{agent_name}] findings[{i}] 必须是字典",
                }

            # 检查必需字段
            required = ["vulnerability_type", "severity", "title"]
            for field in required:
                if field not in finding:
                    return {
                        "valid": False,
                        "error": f"[{agent_name}] findings[{i}] 缺少必需字段: {field}",
                    }

        return {"valid": True, "data": answer}

    @staticmethod
    def _validate_recon_result(answer: Dict, agent_name: str) -> Dict[str, Any]:
        """验证 ReconAgent 的结果格式"""
        # 检查 tech_stack
        tech_stack = answer.get("tech_stack", {})
        if not isinstance(tech_stack, dict):
            return {
                "valid": False,
                "error": f"[{agent_name}] tech_stack 必须是字典",
            }

        # 检查 entry_points
        entry_points = answer.get("entry_points", [])
        if not isinstance(entry_points, list):
            return {
                "valid": False,
                "error": f"[{agent_name}] entry_points 必须是列表",
            }

        return {"valid": True, "data": answer}

    @staticmethod
    def _validate_verification_result(answer: Dict, agent_name: str) -> Dict[str, Any]:
        """验证 VerificationAgent 的结果格式"""
        verdict = answer.get("verdict")
        if verdict not in ["confirmed", "false_positive", "uncertain", None]:
            return {
                "valid": False,
                "error": f"[{agent_name}] verdict 必须是 confirmed/false_positive/uncertain 之一",
            }

        # 检查 confidence
        confidence = answer.get("confidence")
        if confidence is not None and not isinstance(confidence, (int, float)):
            return {
                "valid": False,
                "error": f"[{agent_name}] confidence 必须是数字",
            }

        return {"valid": True, "data": answer}


__all__ = ["OutputValidator"]