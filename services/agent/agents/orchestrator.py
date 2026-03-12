"""
OrchestratorAgent - 总指挥 Agent

负责协调整个审计流程，调度各专业 Agent 协作完成代码安全审计。

工作流程:
1. 调用 ReconAgent 侦察项目
2. 接收侦察结果，传递给 AnalysisAgent
3. 调用 AnalysisAgent 分析漏洞
4. 接收分析结果，传递给 DataflowVerifier
5. 调用 DataflowVerifier 验证漏洞
6. 汇总所有结果，生成最终报告
"""
import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .base import ReActAgent
from ..core.state import AgentState, TaskHandoff
from ...llm.service import LLMService
from ..tools import AgentTool
from ..prompts import build_orchestrator_prompt

logger = logging.getLogger(__name__)


class OrchestratorAgent(ReActAgent):
    """
    总指挥 Agent

    负责协调整个审计流程，调度各专业 Agent 协作完成代码安全审计。

    核心职责:
    1. 调度 ReconAgent 进行项目侦察
    2. 调度 AnalysisAgent 进行漏洞分析
    3. 调度 DataflowVerifier 进行漏洞验证
    4. 汇总所有 Agent 的结果
    5. 生成最终的审计报告
    """

    def __init__(
        self,
        llm_service: LLMService,
        project_root: str,
        tools: Optional[Dict[str, AgentTool]] = None,
        max_iterations: int = 10,
        max_context_length: int = 12000,
    ):
        """
        初始化 OrchestratorAgent

        Args:
            llm_service: LLM 服务
            project_root: 项目根目录
            tools: 可用工具字典
            max_iterations: 最大迭代次数
            max_context_length: 最大上下文长度
        """
        self._project_root = project_root

        super().__init__(
            name="OrchestratorAgent",
            agent_type="orchestrator",
            llm_service=llm_service,
            tools=tools or {},
            max_iterations=max_iterations,
            max_context_length=max_context_length,
        )

        # 审计结果存储
        self._recon_result: Optional[Dict[str, Any]] = None
        self._analysis_result: Optional[Dict[str, Any]] = None
        self._verification_result: Optional[Dict[str, Any]] = None
        self._final_findings: List[Dict[str, Any]] = []

        # 审计统计
        self._audit_start_time: Optional[datetime] = None
        self._audit_end_time: Optional[datetime] = None
        self._agent_execution_times: Dict[str, float] = {}

    @property
    def project_root(self) -> str:
        """获取项目根目录"""
        return self._project_root

    def _get_default_system_prompt(self) -> str:
        """
        获取默认系统提示词

        Returns:
            系统提示词字符串
        """
        return build_orchestrator_prompt(
            project_path=self._project_root
        )

    async def run_audit(
        self,
        project_path: Optional[str] = None,
        skip_recon: bool = False,
        skip_analysis: bool = False,
        skip_verification: bool = False,
    ) -> Dict[str, Any]:
        """
        执行完整的审计流程

        这是 Orchestrator 的核心方法，协调所有 Agent 完成审计。

        Args:
            project_path: 项目路径（可选，默认使用初始化时的路径）
            skip_recon: 跳过侦察阶段
            skip_analysis: 跳过分析阶段
            skip_verification: 跳过验证阶段

        Returns:
            审计结果字典，包含:
            {
                "success": True/False,
                "recon_result": {...},
                "analysis_result": {...},
                "verification_result": {...},
                "final_findings": [...],
                "statistics": {...},
                "duration_seconds": ...
            }
        """
        # 设置项目路径
        target_path = project_path or self._project_root
        self._audit_start_time = datetime.now(timezone.utc)

        logger.debug(f"[{self.name}] 开始审计: {os.path.basename(target_path)}")
        self.record_work("启动完整审计流程")

        try:
            # 阶段 1: 侦察 (ReconAgent)
            if not skip_recon:
                recon_result = await self._run_recon_phase(target_path)
                if not recon_result.get("success"):
                    return self._build_failure_result("侦察阶段失败", recon_result)
                self._recon_result = recon_result
                self.record_work("侦察阶段完成")
            else:
                logger.debug(f"[{self.name}] 跳过侦察阶段")
                self._recon_result = None

            # 阶段 2: 分析 (AnalysisAgent)
            if not skip_analysis:
                analysis_result = await self._run_analysis_phase(target_path)
                if not analysis_result.get("success"):
                    return self._build_failure_result("分析阶段失败", analysis_result)
                self._analysis_result = analysis_result
                self.record_work("分析阶段完成")
            else:
                logger.debug(f"[{self.name}] 跳过分析阶段")
                self._analysis_result = None

            # 阶段 3: 验证 (DataflowVerifier)
            if not skip_verification:
                verification_result = await self._run_verification_phase(target_path)
                if not verification_result.get("success"):
                    # 验证失败不一定是致命错误，可以继续
                    logger.debug(f"[{self.name}] 验证阶段失败，但继续处理")
                    verification_result["success"] = True  # 标记为成功以便继续
                self._verification_result = verification_result
                self.record_work("验证阶段完成")
            else:
                logger.debug(f"[{self.name}] 跳过验证阶段")
                self._verification_result = None

            # 汇总结果
            final_result = self._aggregate_results()

            self._audit_end_time = datetime.now(timezone.utc)
            duration = (self._audit_end_time - self._audit_start_time).total_seconds()

            final_result["duration_seconds"] = duration
            final_result["agent_execution_times"] = self._agent_execution_times

            logger.info(f"[{self.name}] 审计完成，耗时 {duration:.2f} 秒")
            self.record_work(f"审计完成，发现 {len(self._final_findings)} 个漏洞")

            return final_result

        except Exception as e:
            logger.error(f"[{self.name}] 审计过程异常: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "agent_name": self.name,
            }

    async def _run_recon_phase(self, project_path: str) -> Dict[str, Any]:
        """
        运行侦察阶段

        Args:
            project_path: 项目路径

        Returns:
            侦察结果
        """
        logger.debug(f"[{self.name}] 启动 ReconAgent")
        self.add_insight("开始项目侦察")

        start_time = datetime.now(timezone.utc)

        # 动态导入 ReconAgent（避免循环导入）
        from .recon import ReconAgent
        from ..tools import create_file_tools

        # 创建文件工具
        file_tools = create_file_tools(project_root=project_path)

        # 创建 ReconAgent
        recon_agent = ReconAgent(
            llm_service=self._llm_service,
            project_root=project_path,
            tools=file_tools,
            max_iterations=15,
        )

        # 设置 MockLLM 的 Agent 类型（如果支持）
        if hasattr(self._llm_service, 'set_agent_type'):
            self._llm_service.set_agent_type("recon")
            logger.debug(f"[{self.name}] 设置 MockLLM Agent 类型为: recon")

        # 执行侦察
        result = await recon_agent.execute()

        # 记录执行时间
        duration = (datetime.now(timezone.utc) - start_time).total_seconds()
        self._agent_execution_times["recon"] = duration

        if result.get("success"):
            # 提取侦察结果用于后续阶段
            recon_data = result.get("recon_data", {})
            tech_stack = result.get("tech_stack", {})
            high_risk_areas = result.get("high_risk_areas", [])

            self.add_insight(f"侦察完成: 技术栈={tech_stack}, 高风险区域={len(high_risk_areas)}个")

            # 传递给下一步
            result["_handoff_data"] = {
                "tech_stack": tech_stack,
                "high_risk_areas": high_risk_areas,
                "entry_points": result.get("entry_points", []),
                "project_structure": result.get("project_structure", {}),
            }

        return result

    async def _run_analysis_phase(self, project_path: str) -> Dict[str, Any]:
        """
        运行分析阶段

        Args:
            project_path: 项目路径

        Returns:
            分析结果
        """
        logger.info(f"[{self.name}] ===== _run_analysis_phase() 开始 =====")
        self.add_insight("开始漏洞分析")

        start_time = datetime.now(timezone.utc)

        # 动态导入 AnalysisAgent
        from .analysis import AnalysisAgent
        from ..tools import create_file_tools, create_rag_tools

        # 创建工具
        file_tools = create_file_tools(project_root=project_path)
        rag_tools = create_rag_tools(project_root=project_path)
        all_tools = {**file_tools, **rag_tools}

        # 创建 AnalysisAgent
        analysis_agent = AnalysisAgent(
            llm_service=self._llm_service,
            project_root=project_path,
            tools=all_tools,
            max_iterations=20,
        )

        # 设置 MockLLM 的 Agent 类型（如果支持）
        if hasattr(self._llm_service, 'set_agent_type'):
            self._llm_service.set_agent_type("analysis")
            logger.debug(f"[{self.name}] 设置 MockLLM Agent 类型为: analysis")

        # 如果有侦察结果，传递给 AnalysisAgent
        if self._recon_result:
            handoff_data = self._recon_result.get("_handoff_data", {})
            logger.info(f"[{self.name}] 传递侦察结果给 AnalysisAgent: {list(handoff_data.keys())}")
            handoff = TaskHandoff(
                from_agent="ReconAgent",
                to_agent="AnalysisAgent",
                summary="项目侦察完成，发现潜在风险区域",
                key_findings=[],  # Recon 没有漏洞发现
                work_completed=[
                    f"识别技术栈: {handoff_data.get('tech_stack', {})}",
                    f"发现 {len(handoff_data.get('high_risk_areas', []))} 个高风险区域",
                ],
                suggested_actions=[
                    {
                        "type": "analyze",
                        "description": "重点分析高风险区域的代码",
                        "priority": "high",
                    }
                ],
                attention_points=[
                    area.get("area", "") for area in handoff_data.get("high_risk_areas", [])
                ],
                priority_areas=[
                    area.get("file", area.get("directory", ""))
                    for area in handoff_data.get("high_risk_areas", [])
                ],
                context_data=handoff_data,
            )
            analysis_agent.receive_handoff(handoff)

        # 执行分析
        result = await analysis_agent.execute()

        # 记录执行时间
        duration = (datetime.now(timezone.utc) - start_time).total_seconds()
        self._agent_execution_times["analysis"] = duration

        logger.info(f"[{self.name}] AnalysisAgent 返回结果: success={result.get('success')}, "
                   f"keys={list(result.keys())}, "
                   f"has_findings={'findings' in result}, "
                   f"findings_count={result.get('findings_count', 'N/A')}")

        if result.get("success"):
            findings = result.get("findings", [])
            logger.info(f"[{self.name}] 分析阶段发现 {len(findings)} 个潜在漏洞")
            self.add_insight(f"分析完成: 发现 {len(findings)} 个潜在漏洞")

            # 传递给下一步
            result["_handoff_data"] = {
                "findings": findings,
                "findings_count": len(findings),
            }
        else:
            logger.warning(f"[{self.name}] 分析阶段失败: {result.get('error', 'Unknown error')}")

        logger.info(f"[{self.name}] ===== _run_analysis_phase() 结束 =====")

        return result

    async def _run_verification_phase(self, project_path: str) -> Dict[str, Any]:
        """
        运行验证阶段

        Args:
            project_path: 项目路径

        Returns:
            验证结果
        """
        logger.info(f"[{self.name}] ===== _run_verification_phase() 开始 =====")
        self.add_insight("开始漏洞验证")

        start_time = datetime.now(timezone.utc)

        # 动态导入 DataflowVerifier
        from .dataflow_verifier import DataflowVerifier
        from ..tools import create_file_tools, create_knowledge_tools

        # 创建工具
        file_tools = create_file_tools(project_root=project_path)
        knowledge_tools = create_knowledge_tools()
        all_tools = {**file_tools, **knowledge_tools}

        # 创建 DataflowVerifier
        verifier = DataflowVerifier(
            llm_service=self._llm_service,
            project_root=project_path,
            tools=all_tools,
            max_iterations=15,
        )

        # 设置 MockLLM 的 Agent 类型（如果支持）
        if hasattr(self._llm_service, 'set_agent_type'):
            self._llm_service.set_agent_type("verification")
            logger.debug(f"[{self.name}] 设置 MockLLM Agent 类型为: verification")

        # 如果有分析结果，传递给 DataflowVerifier
        findings_to_verify = []
        if self._analysis_result:
            findings_to_verify = self._analysis_result.get("findings", [])
            logger.info(f"[{self.name}] 从分析结果获取到 {len(findings_to_verify)} 个需要验证的漏洞")

            # 创建 TaskHandoff
            handoff_data = self._analysis_result.get("_handoff_data", {})
            handoff = TaskHandoff(
                from_agent="AnalysisAgent",
                to_agent="DataflowVerifier",
                summary=f"代码分析完成，发现 {len(findings_to_verify)} 个潜在漏洞",
                key_findings=findings_to_verify[:10],
                work_completed=[
                    f"使用 RAG 搜索可疑代码",
                    f"分析 {len(findings_to_verify)} 个潜在漏洞",
                ],
                suggested_actions=[
                    {
                        "action": "verify_dataflow",
                        "description": "验证每个疑似漏洞的数据流",
                        "priority": "high",
                    }
                ],
                attention_points=[
                    f"需验证漏洞: {len(findings_to_verify)} 个"
                ],
                priority_areas=[
                    f.get("file_path", "")
                    for f in findings_to_verify[:5]
                    if f.get("file_path")
                ],
                context_data=handoff_data,
            )
            verifier.receive_handoff(handoff)
        else:
            logger.warning(f"[{self.name}] 没有分析结果，findings_to_verify 为空")

        logger.info(f"[{self.name}] 传递给 DataflowVerifier 的 context.findings 数量: {len(findings_to_verify)}")

        # 执行验证
        result = await verifier.execute(
            context={"findings": findings_to_verify}
        )

        # 记录执行时间
        duration = (datetime.now(timezone.utc) - start_time).total_seconds()
        self._agent_execution_times["verification"] = duration

        logger.info(f"[{self.name}] DataflowVerifier 返回结果: success={result.get('success')}, "
                   f"keys={list(result.keys())}, "
                   f"verified={len(result.get('verified', []))}, "
                   f"false_positives={len(result.get('false_positives', []))}, "
                   f"uncertain={len(result.get('uncertain', []))}")

        if result.get("success"):
            verified = result.get("verified", [])
            false_positives = result.get("false_positives", [])
            uncertain = result.get("uncertain", [])

            logger.info(f"[{self.name}] 验证完成: 确认 {len(verified)} 个，"
                       f"排除 {len(false_positives)} 个误报，"
                       f"不确定 {len(uncertain)} 个")

            self.add_insight(
                f"验证完成: 确认 {len(verified)} 个，"
                f"排除 {len(false_positives)} 个误报，"
                f"不确定 {len(uncertain)} 个"
            )
        else:
            logger.warning(f"[{self.name}] 验证阶段失败: {result.get('error', 'Unknown error')}")

        logger.info(f"[{self.name}] ===== _run_verification_phase() 结束 =====")

        return result

    def _aggregate_results(self) -> Dict[str, Any]:
        """
        汇总所有阶段的结果

        Returns:
            最终审计结果
        """
        # 收集确认的漏洞
        verified_findings = []
        if self._verification_result:
            verified_findings = self._verification_result.get("verified", [])
            # 同时包含不确定的（但标记为不确定）
            uncertain_findings = self._verification_result.get("uncertain", [])
            for finding in uncertain_findings:
                finding["is_uncertain"] = True
                verified_findings.append(finding)

        self._final_findings = verified_findings

        # 构建统计信息
        statistics = self._build_statistics()

        # 构建最终结果
        final_result = {
            "success": True,
            "agent_name": self.name,
            "recon_result": self._recon_result or {},
            "analysis_result": self._analysis_result or {},
            "verification_result": self._verification_result or {},
            "final_findings": verified_findings,
            "statistics": statistics,
        }

        return final_result

    def _build_statistics(self) -> Dict[str, Any]:
        """
        构建统计信息

        Returns:
            统计信息字典
        """
        # 基本统计
        stats = {
            "total_findings": len(self._final_findings),
            "by_severity": {
                "critical": 0,
                "high": 0,
                "medium": 0,
                "low": 0,
            },
            "by_type": {},
            "verification_status": {
                "confirmed": 0,
                "false_positive": 0,
                "uncertain": 0,
            },
        }

        # 按严重程度统计
        for finding in self._final_findings:
            severity = finding.get("assessed_severity", finding.get("severity", "low"))
            stats["by_severity"][severity] = stats["by_severity"].get(severity, 0) + 1

        # 按类型统计
        for finding in self._final_findings:
            vtype = finding.get("vulnerability_type", "unknown")
            stats["by_type"][vtype] = stats["by_type"].get(vtype, 0) + 1

        # 验证状态统计
        if self._verification_result:
            stats["verification_status"]["confirmed"] = len(
                self._verification_result.get("verified", [])
            )
            stats["verification_status"]["false_positive"] = len(
                self._verification_result.get("false_positives", [])
            )
            stats["verification_status"]["uncertain"] = len(
                self._verification_result.get("uncertain", [])
            )

        # 添加执行时间统计
        stats["execution_times"] = self._agent_execution_times

        return stats

    def _build_failure_result(
        self,
        error_message: str,
        stage_result: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        构建失败结果

        Args:
            error_message: 错误消息
            stage_result: 阶段结果

        Returns:
            失败结果字典
        """
        return {
            "success": False,
            "error": error_message,
            "stage_result": stage_result,
            "agent_name": self.name,
        }

    def get_audit_summary(self) -> str:
        """
        获取审计摘要

        Returns:
            格式化的审计摘要
        """
        lines = [
            f"# {self.name} 审计摘要",
            "",
            f"**项目**: {self._project_root}",
            "",
        ]

        if self._recon_result:
            lines.append("## 侦察结果")
            tech_stack = self._recon_result.get("tech_stack", {})
            if tech_stack:
                lines.append(f"- 技术栈: {tech_stack}")
            high_risk_areas = self._recon_result.get("high_risk_areas", [])
            lines.append(f"- 高风险区域: {len(high_risk_areas)} 个")
            lines.append("")

        if self._analysis_result:
            findings_count = self._analysis_result.get("findings_count", 0)
            lines.append("## 分析结果")
            lines.append(f"- 发现潜在漏洞: {findings_count} 个")
            lines.append("")

        if self._verification_result:
            lines.append("## 验证结果")
            verified = len(self._verification_result.get("verified", []))
            false_positives = len(self._verification_result.get("false_positives", []))
            uncertain = len(self._verification_result.get("uncertain", []))
            lines.append(f"- 确认漏洞: {verified} 个")
            lines.append(f"- 排除误报: {false_positives} 个")
            lines.append(f"- 不确定: {uncertain} 个")
            lines.append("")

        if self._final_findings:
            lines.append("## 最终确认漏洞")
            for i, finding in enumerate(self._final_findings[:10], 1):
                severity = finding.get("assessed_severity", finding.get("severity", "low"))
                title = finding.get("title", "Unknown")
                lines.append(f"{i}. [{severity.upper()}] {title}")
            if len(self._final_findings) > 10:
                lines.append(f"... 还有 {len(self._final_findings) - 10} 个")
            lines.append("")

        return "\n".join(lines)

    async def execute(
        self,
        task: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        执行审计任务（兼容基类接口）

        Args:
            task: 任务描述
            context: 额外上下文

        Returns:
            执行结果
        """
        # 使用 run_audit 执行完整流程
        return await self.run_audit()


__all__ = ["OrchestratorAgent"]