"""
AnalysisAgent - 漏洞分析专家

负责深度代码审计，发现潜在的安全漏洞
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
from ..prompts import build_analysis_prompt

logger = logging.getLogger(__name__)


class AnalysisAgent(ReActAgent):
    """
    分析 Agent - 漏洞分析专家

    负责对项目进行深度代码审计，发现潜在的安全漏洞
    """

    def __init__(
        self,
        llm_service: LLMService,
        project_root: str,
        tools: Optional[Dict[str, AgentTool]] = None,
        max_iterations: int = 30,
        max_context_length: int = 12000,
    ):
        """
        初始化 AnalysisAgent

        Args:
            llm_service: LLM 服务
            project_root: 项目根目录
            tools: 可用工具字典
            max_iterations: 最大迭代次数
            max_context_length: 最大上下文长度
        """
        self._project_root = project_root

        super().__init__(
            name="AnalysisAgent",
            agent_type="analysis",
            llm_service=llm_service,
            tools=tools or {},
            max_iterations=max_iterations,
            max_context_length=max_context_length,
        )

        # 分析结果
        self._findings: List[Dict[str, Any]] = []
        self._analyzed_files: set = set()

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
        return build_analysis_prompt(
            tech_stack=None,
            high_risk_areas=None,
            handoff_context=self.get_handoff_context(),
        )

    def get_analysis_results(self) -> Dict[str, Any]:
        """
        获取分析结果

        Returns:
            分析结果字典
        """
        return {
            "findings": self._findings,
            "analyzed_files": list(self._analyzed_files),
        }

    async def execute(
        self,
        task: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        执行分析任务

        Args:
            task: 任务描述（可选，默认为标准分析任务）
            context: 额外上下文（可选）

        Returns:
            分析结果字典
        """
        logger.info(f"[{self.name}] ===== AnalysisAgent.execute() 开始 =====")

        # 从交接信息获取上下文
        tech_stack = {}
        high_risk_areas = []
        if self._incoming_handoff:
            tech_stack = self._incoming_handoff.context_data.get("tech_stack", {})
            high_risk_areas = self._incoming_handoff.context_data.get("high_risk_areas", [])

        logger.info(f"[{self.name}] 交接上下文: tech_stack={tech_stack}, high_risk_areas={len(high_risk_areas)}个")

        # 更新系统提示词
        self._system_prompt = build_analysis_prompt(
            tech_stack=tech_stack,
            high_risk_areas=high_risk_areas,
            handoff_context=self.get_handoff_context(),
        )

        # 设置默认任务
        if not task:
            if high_risk_areas:
                task = (
                    f"请对项目 {self._project_root} 进行安全分析，"
                    f"优先分析以下高风险区域：{[area.get('area', '') for area in high_risk_areas[:5]]}。"
                )
            else:
                task = (
                    f"请对项目 {self._project_root} 进行全面的安全漏洞分析，"
                    f"使用 RAG 搜索查找可疑代码，然后深入分析。"
                )

        logger.info(f"[{self.name}] 任务描述: {task[:200]}...")

        # 执行 ReAct 循环
        result = await self.run(
            task=task,
            context=context or {}
        )

        logger.info(f"[{self.name}] ReAct 循环结果: success={result.get('success')}, "
                   f"has_final_answer={'final_answer' in result}")

        # 提取结构化结果
        if result.get("success"):
            final_answer = result.get("final_answer")
            logger.info(f"[{self.name}] Final Answer 类型: {type(final_answer)}, "
                       f"内容: {str(final_answer)[:200] if final_answer else 'None'}...")

            # 尝试从 final_answer 中解析结果
            structured_result = self._parse_analysis_output(
                result.get("final_answer", "")
            )

            logger.info(f"[{self.name}] 解析后的结构化结果: {structured_result is not None}, "
                       f"has_findings={structured_result is not None and 'findings' in structured_result}")

            # 合并结果
            if structured_result and "findings" in structured_result:
                findings = structured_result["findings"]
                logger.info(f"[{self.name}] 成功提取 {len(findings)} 个漏洞")
                self._findings = findings
                result.update({
                    "findings": findings,
                    "findings_count": len(findings),
                })

                # 记录分析的文件
                for finding in findings:
                    file_path = finding.get("file_path", "")
                    if file_path:
                        self._analyzed_files.add(file_path)

                # 添加洞察
                if findings:
                    self.add_insight(f"发现 {len(findings)} 个潜在漏洞")
                    severity_counts = {}
                    for f in findings:
                        sev = f.get("severity", "unknown")
                        severity_counts[sev] = severity_counts.get(sev, 0) + 1
                    self.add_insight(f"漏洞分布: {severity_counts}")
            else:
                logger.warning(f"[{self.name}] 无法从 final_answer 中提取 findings，"
                               f"structured_result={structured_result}")
        else:
            logger.warning(f"[{self.name}] ReAct 循环失败，无法提取结果")

        logger.info(f"[{self.name}] ===== AnalysisAgent.execute() 结束，返回 findings_count={result.get('findings_count', 0)} =====")

        return result

    def _parse_analysis_output(self, output) -> Optional[Dict[str, Any]]:
        """
        解析分析输出

        尝试从 LLM 输出中提取结构化的分析结果

        Args:
            output: LLM 输出文本或已解析的字典

        Returns:
            解析后的结果字典，解析失败返回 None
        """
        logger.info(f"[{self.name}] ===== _parse_analysis_output() 开始 =====")
        logger.info(f"[{self.name}] Output 类型: {type(output)}, 内容: {str(output)[:200] if output else 'None'}...")

        # 如果 output 已经是字典（被 JSON 解析器解析过）
        if isinstance(output, dict):
            logger.info(f"[{self.name}] Output 是字典，键: {list(output.keys())}")
            # 验证包含必要字段
            if "findings" in output:
                logger.info(f"[{self.name}] 找到 'findings' 键，数量: {len(output.get('findings', []))}")
                # 确保每个 finding 都有必要的字段
                validated_findings = []
                for i, finding in enumerate(output.get("findings", [])):
                    if isinstance(finding, dict):
                        validated_findings.append({
                            "vulnerability_type": finding.get("vulnerability_type", "other"),
                            "severity": finding.get("severity", "medium"),
                            "title": finding.get("title", "Unknown"),
                            "description": finding.get("description", ""),
                            "file_path": finding.get("file_path", ""),
                            "line_start": finding.get("line_start", finding.get("line", 0)),
                            "line_end": finding.get("line_end", finding.get("line_start", finding.get("line", 0))),
                            "code_snippet": finding.get("code_snippet", ""),
                            "source": finding.get("source", ""),
                            "sink": finding.get("sink", ""),
                            "sanitizer": finding.get("sanitizer"),
                            "is_verified": False,
                            "confidence": finding.get("confidence", 0.7),
                            "suggestion": finding.get("suggestion", ""),
                        })
                logger.info(f"[{self.name}] 验证后的 findings 数量: {len(validated_findings)}")

                output["findings"] = validated_findings
                logger.info(f"[{self.name}] ===== _parse_analysis_output() 成功返回 =====")
                return output
            # 如果不包含必要字段，返回 None
            logger.warning(f"[{self.name}] 字典不包含 'findings' 键，返回 None")
            logger.info(f"[{self.name}] ===== _parse_analysis_output() 失败返回 =====")
            return None

        # 尝试直接解析 JSON（如果 output 是字符串）
        logger.info(f"[{self.name}] Output 不是字典，尝试解析 JSON 字符串")
        try:
            # 清理可能的 markdown 代码块标记
            clean_output = str(output).strip()
            logger.debug(f"[{self.name}] 原始字符串前300字符: {clean_output[:300]}")

            if clean_output.startswith("```"):
                # 移除代码块标记
                clean_output = re.sub(r'^```(?:json)?\s*', '', clean_output)
                clean_output = re.sub(r'\s*```\s*$', '', clean_output)
                logger.debug(f"[{self.name}] 清理代码块后前300字符: {clean_output[:300]}")

            # 尝试解析 JSON
            data = json.loads(clean_output)
            logger.info(f"[{self.name}] JSON 字符串解析成功，键: {list(data.keys())}")

            # 验证包含必要字段
            if "findings" in data:
                logger.info(f"[{self.name}] JSON 字符串中找到 'findings' 键，数量: {len(data.get('findings', []))}")
                # 确保每个 finding 都有必要的字段
                validated_findings = []
                for finding in data.get("findings", []):
                    if isinstance(finding, dict):
                        validated_findings.append({
                            "vulnerability_type": finding.get("vulnerability_type", "other"),
                            "severity": finding.get("severity", "medium"),
                            "title": finding.get("title", "Unknown"),
                            "description": finding.get("description", ""),
                            "file_path": finding.get("file_path", ""),
                            "line_start": finding.get("line_start", finding.get("line", 0)),
                            "line_end": finding.get("line_end", finding.get("line_start", finding.get("line", 0))),
                            "code_snippet": finding.get("code_snippet", ""),
                            "source": finding.get("source", ""),
                            "sink": finding.get("sink", ""),
                            "sanitizer": finding.get("sanitizer"),
                            "is_verified": False,
                            "confidence": finding.get("confidence", 0.7),
                            "suggestion": finding.get("suggestion", ""),
                        })

                data["findings"] = validated_findings
                logger.info(f"[{self.name}] ===== _parse_analysis_output() 成功返回 (JSON 字符串) =====")
                return data
            else:
                logger.warning(f"[{self.name}] JSON 字符串不包含 'findings' 键")

        except json.JSONDecodeError as e:
            logger.warning(f"[{self.name}] JSON 字符串解析失败: {e}")
            logger.debug(f"[{self.name}] 解析失败的字符串前300字符: {str(output)[:300]}")

        # 尝试从文本中提取漏洞信息
        findings = []

        # 查找漏洞模式
        vulnerability_patterns = {
            "sql_injection": ["SQL 注入", "sql injection", "sqli"],
            "xss": ["XSS", "跨站脚本", "cross-site scripting"],
            "command_injection": ["命令注入", "command injection", "命令执行"],
            "path_traversal": ["路径遍历", "path traversal", "目录遍历"],
            "ssrf": ["SSRF", "服务端请求伪造"],
            "hardcoded_secret": ["硬编码", "hardcoded", "密钥泄露"],
        }

        lines = output.split('\n')
        current_finding = {}

        for i, line in enumerate(lines):
            line_lower = line.lower()

            # 检测漏洞类型
            for vuln_type, patterns in vulnerability_patterns.items():
                if any(pattern.lower() in line_lower for pattern in patterns):
                    if current_finding:
                        findings.append(current_finding)
                    current_finding = {
                        "vulnerability_type": vuln_type,
                        "severity": "medium",
                        "title": line.strip(),
                        "description": "",
                    }
                    break

            # 检测文件路径
            file_match = re.search(r'([\w/\\]+\.pyw?):?(\d+)', line)
            if file_match and current_finding:
                current_finding["file_path"] = file_match.group(1)
                if file_match.group(2):
                    current_finding["line_start"] = int(file_match.group(2))

        if current_finding:
            findings.append(current_finding)

        if findings:
            return {"findings": findings, "summary": f"从文本中提取 {len(findings)} 个潜在漏洞"}

        return None

    def create_handoff_for_verification(self) -> TaskHandoff:
        """
        创建传递给 Verification Agent 的任务交接

        Returns:
            TaskHandoff 对象
        """
        # 按严重程度排序
        severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        sorted_findings = sorted(
            self._findings,
            key=lambda x: severity_order.get(x.get("severity", "low"), 3)
        )

        # 提取关键发现
        key_findings = sorted_findings[:10]

        # 建议的验证行动
        suggested_actions = []
        for finding in sorted_findings[:5]:
            suggested_actions.append({
                "action": "verify_dataflow",
                "target": finding.get("file_path", ""),
                "line": finding.get("line_start", 0),
                "vulnerability_type": finding.get("vulnerability_type", "unknown"),
                "reason": f"验证 {finding.get('title', '未知漏洞')}",
                "priority": finding.get("severity", "medium"),
            })

        # 需要关注的文件
        attention_points = []
        files_with_findings = {}
        for f in self._findings:
            fp = f.get("file_path", "")
            if fp:
                files_with_findings[fp] = files_with_findings.get(fp, 0) + 1

        for fp, count in sorted(files_with_findings.items(), key=lambda x: x[1], reverse=True)[:10]:
            attention_points.append(f"{fp} ({count} 个漏洞)")

        # 洞察
        insights = [
            f"发现 {len(self._findings)} 个潜在漏洞",
            f"分析了 {len(self._analyzed_files)} 个文件",
        ]

        severity_counts = {}
        type_counts = {}
        for f in self._findings:
            sev = f.get("severity", "unknown")
            vtype = f.get("vulnerability_type", "unknown")
            severity_counts[sev] = severity_counts.get(sev, 0) + 1
            type_counts[vtype] = type_counts.get(vtype, 0) + 1

        insights.append(f"严重程度分布: {severity_counts}")
        insights.append(f"漏洞类型分布: {type_counts}")

        # 优先验证区域
        priority_areas = [f.get("file_path", "") for f in sorted_findings[:5] if f.get("file_path")]

        # 构建摘要
        high_count = severity_counts.get("critical", 0) + severity_counts.get("high", 0)
        summary = (
            f"完成代码分析，发现 {len(self._findings)} 个潜在漏洞，"
            f"其中 {high_count} 个高危漏洞需要验证"
        )

        # 上下文数据
        context_data = {
            "findings_count": len(self._findings),
            "severity_distribution": severity_counts,
            "vulnerability_types": type_counts,
            "analyzed_files": list(self._analyzed_files),
        }

        return self.create_handoff(
            to_agent="Verification",
            summary=summary,
            key_findings=key_findings,
            suggested_actions=suggested_actions,
            attention_points=attention_points,
            priority_areas=priority_areas,
            context_data=context_data,
        )

    def get_stats_summary(self) -> str:
        """
        获取统计摘要

        Returns:
            格式化的统计信息
        """
        lines = [
            f"## {self.name} 分析结果摘要",
            "",
            f"**项目路径**: {self._project_root}",
            "",
        ]

        if self._findings:
            lines.append(f"**发现漏洞**: {len(self._findings)} 个")

            severity_counts = {}
            for f in self._findings:
                sev = f.get("severity", "unknown")
                severity_counts[sev] = severity_counts.get(sev, 0) + 1

            lines.append("\n**严重程度分布**:")
            for sev in ["critical", "high", "medium", "low"]:
                count = severity_counts.get(sev, 0)
                if count > 0:
                    lines.append(f"- {sev.upper()}: {count}")

            lines.append(f"\n**漏洞类型**:")
            type_counts = {}
            for f in self._findings:
                vtype = f.get("vulnerability_type", "unknown")
                type_counts[vtype] = type_counts.get(vtype, 0) + 1

            for vtype, count in sorted(type_counts.items(), key=lambda x: x[1], reverse=True)[:5]:
                lines.append(f"- {vtype}: {count}")

        if self._analyzed_files:
            lines.append(f"\n**分析文件**: {len(self._analyzed_files)} 个")

        return "\n".join(lines)


__all__ = ["AnalysisAgent"]
