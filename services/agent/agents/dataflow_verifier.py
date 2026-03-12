"""
DataflowVerifier - 数据流验证 Agent

核心功能：
1. 接收 AnalysisAgent 发现的疑似漏洞
2. 使用知识库规则进行验证
3. 追踪污点来源
4. 检查过滤器
5. 计算置信度

这是 Day 5 的核心功能，实现静态污点追踪验证。
"""
import asyncio
import json
import logging
import re
from typing import Any, Dict, List, Optional

from .base import ReActAgent
from ..core.state import AgentState, TaskHandoff
from ...llm.service import LLMService
from ..tools import AgentTool
from ..prompts import build_verification_prompt
from ..scoring import (
    score_verification_result,
    score_batch_results,
    assess_severity,
)

logger = logging.getLogger(__name__)


class DataflowVerifier(ReActAgent):
    """
    数据流验证 Agent

    负责验证 AnalysisAgent 发现的疑似漏洞是否真实存在。

    核心创新点：使用静态污点追踪替代动态沙箱检测
    """

    def __init__(
        self,
        llm_service: LLMService,
        project_root: str,
        tools: Optional[Dict[str, AgentTool]] = None,
        max_iterations: int = 25,
        max_context_length: int = 12000,
    ):
        """
        初始化 DataflowVerifier

        Args:
            llm_service: LLM 服务
            project_root: 项目根目录
            tools: 可用工具字典
            max_iterations: 最大迭代次数
            max_context_length: 最大上下文长度
        """
        self._project_root = project_root

        super().__init__(
            name="DataflowVerifier",
            agent_type="verification",
            llm_service=llm_service,
            tools=tools or {},
            max_iterations=max_iterations,
            max_context_length=max_context_length,
        )

        # 验证结果
        self._verified_findings: List[Dict[str, Any]] = []
        self._false_positives: List[Dict[str, Any]] = []
        self._uncertain_findings: List[Dict[str, Any]] = []

    @property
    def project_root(self) -> str:
        """获取项目根目录"""
        return self._project_root

    def _get_default_system_prompt(self) -> str:
        """获取默认系统提示词"""
        return build_verification_prompt(
            handoff_context=self.get_handoff_context(),
        )

    def get_verification_results(self) -> Dict[str, Any]:
        """
        获取验证结果

        Returns:
            验证结果字典
        """
        return {
            "verified": self._verified_findings,
            "false_positives": self._false_positives,
            "uncertain": self._uncertain_findings,
            "statistics": {
                "total_verified": len(self._verified_findings),
                "total_false_positives": len(self._false_positives),
                "total_uncertain": len(self._uncertain_findings),
            },
        }

    async def execute(
        self,
        task: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        执行验证任务

        Args:
            task: 任务描述（可选）
            context: 额外上下文（可选），应包含 findings 键

        Returns:
            验证结果字典
        """
        logger.info(f"[{self.name}] ===== DataflowVerifier.execute() 开始 =====")
        logger.info(f"[{self.name}] 接收到的 context: {context is not None}, keys={list(context.keys()) if context else 'None'}")
        logger.info(f"[{self.name}] 接收到的 handoff: {self._incoming_handoff is not None}, "
                   f"key_findings数量={len(self._incoming_handoff.key_findings) if self._incoming_handoff else 0}")

        # 从上下文获取疑似漏洞列表
        findings = context.get("findings", []) if context else []
        logger.info(f"[{self.name}] 从 context.get('findings') 获取到: {len(findings)} 个")

        if not findings and self._incoming_handoff:
            findings = self._incoming_handoff.key_findings
            logger.debug(f"[{self.name}] 从 handoff 获取: {len(findings)} 个")

        logger.debug(f"[{self.name}] 需要验证: {len(findings)} 个疑似漏洞")

        if not findings:
            logger.debug(f"[{self.name}] 没有需要验证的漏洞")
            return {
                "success": False,
                "error": "没有需要验证的漏洞",
                "agent_name": self.name,
            }

        logger.debug(f"[{self.name}] 开始验证 {len(findings)} 个疑似漏洞")

        # 更新系统提示词
        self._system_prompt = build_verification_prompt(
            handoff_context=self.get_handoff_context(),
        )

        # 设置默认任务
        if not task:
            task = (
                f"请验证 {len(findings)} 个疑似漏洞，"
                f"使用数据流追踪判断每个漏洞是否真实存在。"
            )

        # 批量验证
        result = await self._verify_batch(findings)

        logger.info(f"[{self.name}] ===== DataflowVerifier.execute() 结束 =====")

        return result

    async def _verify_batch(
        self,
        findings: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        批量验证漏洞

        Args:
            findings: 疑似漏洞列表

        Returns:
            验证结果汇总
        """
        verified = []
        false_positives = []
        uncertain = []

        # 按严重程度排序
        severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        sorted_findings = sorted(
            findings,
            key=lambda x: severity_order.get(x.get("severity", "low"), 3)
        )

        for i, finding in enumerate(sorted_findings):
            logger.info(f"[{self.name}] 验证漏洞 {i+1}/{len(findings)}: {finding.get('title', 'Unknown')}")

            # 验证单个漏洞
            result = await self._verify_single_finding(finding)

            if result.get("success"):
                final_answer = result.get("final_answer", {})
                verdict = final_answer.get("verdict", "uncertain")

                # 评分
                scored = score_verification_result(final_answer)

                # 添加原始 finding 信息
                scored.update({
                    k: v for k, v in finding.items()
                    if k not in scored or scored.get(k) is None
                })

                # 评估严重程度
                scored["assessed_severity"] = assess_severity(
                    scored.get("vulnerability_type", ""),
                    scored.get("confidence", 0.5),
                )

                if verdict == "confirmed":
                    verified.append(scored)
                    self.add_insight(f"确认漏洞: {finding.get('title', 'Unknown')} (置信度: {scored.get('confidence', 0):.2f})")
                elif verdict == "false_positive":
                    false_positives.append(scored)
                    self.add_insight(f"误报: {finding.get('title', 'Unknown')} (置信度: {scored.get('confidence', 0):.2f})")
                else:
                    uncertain.append(scored)
                    self.add_insight(f"不确定: {finding.get('title', 'Unknown')} (置信度: {scored.get('confidence', 0):.2f})")
            else:
                # 验证失败，标记为不确定
                uncertain.append({
                    **finding,
                    "verdict": "uncertain",
                    "confidence": 0.3,
                    "error": result.get("error", "验证失败"),
                })

        # 保存结果
        self._verified_findings = verified
        self._false_positives = false_positives
        self._uncertain_findings = uncertain

        # 构建摘要
        summary = self._build_summary(verified, false_positives, uncertain)

        return {
            "success": True,
            "verified": verified,
            "false_positives": false_positives,
            "uncertain": uncertain,
            "summary": summary,
            "statistics": {
                "total": len(findings),
                "confirmed": len(verified),
                "false_positives": len(false_positives),
                "uncertain": len(uncertain),
            },
            "agent_name": self.name,
            "iterations": self._state.iteration,
        }

    async def _verify_single_finding(
        self,
        finding: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        验证单个漏洞

        Args:
            finding: 疑似漏洞信息

        Returns:
            验证结果
        """
        vuln_type = finding.get("vulnerability_type", "")
        file_path = finding.get("file_path", "")
        line_start = finding.get("line_start", 0)

        # 构建验证任务
        task = self._build_verification_task(finding)

        # 执行 ReAct 循环验证
        result = await self.run(task=task)

        return result

    def _build_verification_task(self, finding: Dict[str, Any]) -> str:
        """
        构建验证任务描述

        Args:
            finding: 漏洞信息

        Returns:
            任务描述
        """
        vuln_type = finding.get("vulnerability_type", "")
        file_path = finding.get("file_path", "")
        line_start = finding.get("line_start", 0)
        line_end = finding.get("line_end", line_start)
        code_snippet = finding.get("code_snippet", "")
        source = finding.get("source", "")
        sink = finding.get("sink", "")
        severity = finding.get("severity", "medium")

        task_parts = [
            f"请验证以下疑似漏洞是否真实存在：",
            "",
            f"**漏洞类型**: {vuln_type}",
            f"**严重程度**: {severity}",
            f"**文件**: {file_path}",
            f"**行号**: {line_start}-{line_end}",
            "",
        ]

        if code_snippet:
            task_parts.extend([
                f"**代码片段**:",
                f"```",
                code_snippet,
                f"```",
                "",
            ])

        if source:
            task_parts.append(f"**污点来源**: {source}")

        if sink:
            task_parts.append(f"**危险函数**: {sink}")

        task_parts.extend([
            "",
            "验证步骤：",
            "1. 使用 read_file 读取完整代码",
            "2. 使用 get_vuln_rules 获取验证规则",
            "3. 追踪数据流：从 Source 到 Sink",
            "4. 检查是否有有效过滤器",
            "5. 输出验证结果",
            "",
            "输出格式：",
            "```",
            "Final Answer: {",
            '    "verdict": "confirmed" | "false_positive" | "uncertain",',
            '    "dataflow_path": [',
            '        {"line": 40, "description": "user_id 从路由参数获取"},',
            '        {"line": 42, "description": "直接拼接到 query"},',
            '        {"line": 43, "description": "传入 cursor.execute()"}',
            '    ],',
            '    "sanitizer_found": null,',
            '    "reasoning": "详细的分析过程",',
            '    "confidence": 0.95',
            "}",
            "```",
        ])

        return "\n".join(task_parts)

    def _build_summary(
        self,
        verified: List[Dict[str, Any]],
        false_positives: List[Dict[str, Any]],
        uncertain: List[Dict[str, Any]],
    ) -> str:
        """
        构建验证摘要

        Args:
            verified: 确认的漏洞列表
            false_positives: 误报列表
            uncertain: 不确定的列表

        Returns:
            摘要字符串
        """
        parts = [
            f"## 验证完成摘要",
            "",
            f"- **确认漏洞**: {len(verified)} 个",
            f"- **排除误报**: {len(false_positives)} 个",
            f"- **不确定**: {len(uncertain)} 个",
            f"- **总计**: {len(verified) + len(false_positives) + len(uncertain)} 个",
            "",
        ]

        if verified:
            parts.append("### 确认漏洞详情")
            for i, v in enumerate(verified[:5], 1):
                parts.append(
                    f"{i}. [{v.get('assessed_severity', v.get('severity', 'medium')).upper()}] "
                    f"{v.get('title', 'Unknown')} "
                    f"(置信度: {v.get('confidence', 0):.2f})"
                )

            if len(verified) > 5:
                parts.append(f"... 还有 {len(verified) - 5} 个")
            parts.append("")

        if false_positives:
            parts.append("### 排除误报")
            for i, fp in enumerate(false_positives[:3], 1):
                parts.append(f"{i}. {fp.get('title', 'Unknown')}: {fp.get('reasoning', '')[:50]}...")
            parts.append("")

        return "\n".join(parts)

    def create_handoff_for_orchestrator(self) -> TaskHandoff:
        """
        创建传递给 Orchestrator 的任务交接

        Returns:
            TaskHandoff 对象
        """
        # 按置信度排序确认的漏洞
        verified_sorted = sorted(
            self._verified_findings,
            key=lambda x: x.get("confidence", 0),
            reverse=True
        )

        # 构建建议
        suggested_actions = []
        if self._verified_findings:
            suggested_actions.append({
                "action": "generate_report",
                "description": "生成包含所有确认漏洞的审计报告",
                "priority": "high",
            })

        if self._uncertain_findings:
            suggested_actions.append({
                "action": "manual_review",
                "description": f"人工审查 {len(self._uncertain_findings)} 个不确定的漏洞",
                "priority": "medium",
            })

        # 构建摘要
        summary = (
            f"验证完成，确认 {len(self._verified_findings)} 个漏洞，"
            f"排除 {len(self._false_positives)} 个误报"
        )

        # 构建优先修复区域
        priority_areas = []
        for v in verified_sorted[:5]:
            if v.get("file_path"):
                priority_areas.append(v["file_path"])

        return self.create_handoff(
            to_agent="Orchestrator",
            summary=summary,
            key_findings=verified_sorted[:10],
            suggested_actions=suggested_actions,
            attention_points=[
                f"确认漏洞: {len(self._verified_findings)} 个",
                f"需要修复: {len([v for v in self._verified_findings if v.get('assessed_severity') in ['critical', 'high']])} 个高危以上",
            ],
            priority_areas=priority_areas,
            context_data={
                "verification_results": {
                    "verified": self._verified_findings,
                    "false_positives": self._false_positives,
                    "uncertain": self._uncertain_findings,
                },
                "statistics": {
                    "total_verified": len(self._verified_findings),
                    "total_false_positives": len(self._false_positives),
                    "total_uncertain": len(self._uncertain_findings),
                },
            },
        )

    def get_stats_summary(self) -> str:
        """
        获取统计摘要

        Returns:
            格式化的统计信息
        """
        lines = [
            f"## {self.name} 验证结果摘要",
            "",
            f"**项目路径**: {self._project_root}",
            "",
        ]

        if self._verified_findings:
            lines.append(f"**确认漏洞**: {len(self._verified_findings)} 个")

            severity_counts = {}
            for f in self._verified_findings:
                sev = f.get("assessed_severity", f.get("severity", "unknown"))
                severity_counts[sev] = severity_counts.get(sev, 0) + 1

            lines.append("\n**严重程度分布**:")
            for sev in ["critical", "high", "medium", "low"]:
                count = severity_counts.get(sev, 0)
                if count > 0:
                    lines.append(f"- {sev.upper()}: {count}")

        if self._false_positives:
            lines.append(f"\n**排除误报**: {len(self._false_positives)} 个")

        if self._uncertain_findings:
            lines.append(f"\n**不确定**: {len(self._uncertain_findings)} 个")

        # 平均置信度
        all_confidences = (
            [f.get("confidence", 0.5) for f in self._verified_findings] +
            [f.get("confidence", 0.5) for f in self._false_positives]
        )
        if all_confidences:
            avg_conf = sum(all_confidences) / len(all_confidences)
            lines.append(f"\n**平均置信度**: {avg_conf:.2f}")

        return "\n".join(lines)


__all__ = ["DataflowVerifier"]