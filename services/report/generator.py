"""
报告生成模块

生成 Markdown 格式的审计报告
"""
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


class ReportGenerator:
    """
    报告生成器

    负责将审计结果转换为格式化的 Markdown 报告

    功能:
    1. 接收验证后的漏洞列表
    2. 生成 Markdown 格式报告
    3. 包含统计信息、漏洞详情、修复建议
    4. 支持中英文输出
    """

    def __init__(
        self,
        output_language: str = "zh",
        include_code_snippets: bool = True,
        include_dataflow: bool = True,
    ):
        """
        初始化报告生成器

        Args:
            output_language: 输出语言 ("zh" 或 "en")
            include_code_snippets: 是否包含代码片段
            include_dataflow: 是否包含数据流追踪信息
        """
        self._output_language = output_language
        self._include_code_snippets = include_code_snippets
        self._include_dataflow = include_dataflow

    def generate_markdown(
        self,
        project_path: str,
        findings: List[Dict[str, Any]],
        statistics: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        生成 Markdown 报告

        Args:
            project_path: 项目路径
            findings: 漏洞列表
            statistics: 统计信息
            metadata: 元数据（审计时间、模型等）

        Returns:
            Markdown 格式的报告字符串
        """
        if self._output_language == "zh":
            return self._generate_markdown_zh(project_path, findings, statistics, metadata)
        else:
            return self._generate_markdown_en(project_path, findings, statistics, metadata)

    def _generate_markdown_zh(
        self,
        project_path: str,
        findings: List[Dict[str, Any]],
        statistics: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        """生成中文 Markdown 报告"""
        lines = []

        # 标题
        lines.append("# Mini-DeepAudit 审计报告")
        lines.append("")

        # 元信息
        lines.append("**项目路径**: `" + project_path + "`")
        if metadata:
            audit_time = metadata.get("audit_time") or metadata.get("generated_at")
            if audit_time:
                lines.append(f"**审计时间**: {audit_time}")
            model = metadata.get("model")
            if model:
                lines.append(f"**LLM 模型**: {model}")
            duration = metadata.get("duration_seconds")
            if duration:
                lines.append(f"**审计耗时**: {duration:.2f} 秒")
        lines.append("")

        lines.append("---")
        lines.append("")

        # 项目概述
        lines.append("## 项目概述")
        lines.append("")

        if statistics:
            recon_result = metadata.get("recon_result", {}) if metadata else {}
            if recon_result:
                tech_stack = recon_result.get("tech_stack", {})
                if tech_stack:
                    lines.append("**技术栈**:")
                    for category, value in tech_stack.items():
                        if isinstance(value, list) and value:
                            lines.append(f"- {category}: {', '.join(value)}")
                        else:
                            lines.append(f"- {category}: {value}")
                    lines.append("")

                entry_points = recon_result.get("entry_points", [])
                if entry_points:
                    lines.append(f"**入口点**: {len(entry_points)} 个")
                    for ep in entry_points[:5]:
                        if "file" in ep:
                            lines.append(f"- [{ep.get('type', 'unknown')}] `{ep['file']}`")
                    lines.append("")

        # 审计结果统计
        lines.append("## 审计结果统计")
        lines.append("")

        by_severity = statistics.get("by_severity", {})
        total_verified = statistics.get("total_findings", len(findings))
        verification_status = statistics.get("verification_status", {})

        lines.append("| 严重程度 | 确认漏洞 | 排除误报 | 总计 |")
        lines.append("|---------|---------|---------|------|")

        total_by_severity = {"critical": 0, "high": 0, "medium": 0, "low": 0}
        for sev in ["critical", "high", "medium", "low"]:
            count = by_severity.get(sev, 0)
            total_by_severity[sev] = count
            sev_label = {
                "critical": "Critical",
                "high": "High",
                "medium": "Medium",
                "low": "Low"
            }[sev]
            lines.append(f"| {sev_label} | {count} | - | {count} |")

        total = sum(total_by_severity.values())
        lines.append(f"| **总计** | **{total}** | {verification_status.get('false_positive', 0)} | **{total + verification_status.get('false_positive', 0)}** |")
        lines.append("")

        # 确认漏洞详情
        if findings:
            lines.append("## 确认漏洞详情")
            lines.append("")

            # 按严重程度排序
            severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "": 4}
            sorted_findings = sorted(
                findings,
                key=lambda x: severity_order.get(
                    x.get("assessed_severity", x.get("severity", "")),
                    99
                )
            )

            for i, finding in enumerate(sorted_findings, 1):
                lines.extend(self._format_finding_zh(finding, i))
                lines.append("")

        # 排除误报
        if verification_status.get("false_positive", 0) > 0:
            lines.append("## 排除误报")
            lines.append("")
            lines.append("以下发现被判定为误报，无需修复：")
            lines.append("")

        # 执行摘要
        lines.append("---")
        lines.append("")
        lines.append("*报告由 Mini-DeepAudit 自动生成*")

        return "\n".join(lines)

    def _generate_markdown_en(
        self,
        project_path: str,
        findings: List[Dict[str, Any]],
        statistics: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        """生成英文 Markdown 报告"""
        lines = []

        # Title
        lines.append("# Mini-DeepAudit Audit Report")
        lines.append("")

        # Metadata
        lines.append("**Project Path**: `" + project_path + "`")
        if metadata:
            audit_time = metadata.get("audit_time") or metadata.get("generated_at")
            if audit_time:
                lines.append(f"**Audit Time**: {audit_time}")
            model = metadata.get("model")
            if model:
                lines.append(f"**LLM Model**: {model}")
            duration = metadata.get("duration_seconds")
            if duration:
                lines.append(f"**Duration**: {duration:.2f}s")
        lines.append("")

        lines.append("---")
        lines.append("")

        # Project Overview
        lines.append("## Project Overview")
        lines.append("")

        # Statistics
        lines.append("## Audit Statistics")
        lines.append("")

        by_severity = statistics.get("by_severity", {})
        total_findings = statistics.get("total_findings", len(findings))

        lines.append("| Severity | Confirmed | False Positives | Total |")
        lines.append("|----------|-----------|----------------|-------|")

        total_by_severity = {"critical": 0, "high": 0, "medium": 0, "low": 0}
        for sev in ["critical", "high", "medium", "low"]:
            count = by_severity.get(sev, 0)
            total_by_severity[sev] = count
            sev_label = sev.capitalize()
            lines.append(f"| {sev_label} | {count} | - | {count} |")

        total = sum(total_by_severity.values())
        lines.append(f"| **Total** | **{total}** | - | **{total}** |")
        lines.append("")

        # Findings Details
        if findings:
            lines.append("## Confirmed Findings")
            lines.append("")

            severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "": 4}
            sorted_findings = sorted(
                findings,
                key=lambda x: severity_order.get(
                    x.get("assessed_severity", x.get("severity", "")),
                    99
                )
            )

            for i, finding in enumerate(sorted_findings, 1):
                lines.extend(self._format_finding_en(finding, i))
                lines.append("")

        lines.append("---")
        lines.append("")
        lines.append("*Report generated by Mini-DeepAudit*")

        return "\n".join(lines)

    def _format_finding_zh(self, finding: Dict[str, Any], index: int) -> List[str]:
        """格式化单个漏洞（中文）"""
        lines = []

        # 严重程度和标题
        severity = finding.get("assessed_severity", finding.get("severity", "medium"))
        title = finding.get("title", "Unknown Vulnerability")

        severity_emoji = {
            "critical": "[CRITICAL]",
            "high": "[HIGH]",
            "medium": "[MEDIUM]",
            "low": "[LOW]",
        }.get(severity, f"[{severity.upper()}]")

        lines.append(f"### {severity_emoji} {title}")
        lines.append("")

        # 位置信息
        file_path = finding.get("file_path", "")
        line_start = finding.get("line_start", finding.get("line", 0))
        line_end = finding.get("line_end", line_start)

        if file_path:
            lines.append(f"**位置**: `{file_path}:{line_start}-{line_end}`")
            lines.append("")

        # 代码片段
        if self._include_code_snippets:
            code_snippet = finding.get("code_snippet", "")
            if code_snippet:
                lines.append("**代码片段**:")
                lines.append("```")
                lines.append(code_snippet)
                lines.append("```")
                lines.append("")

        # 数据流追踪
        if self._include_dataflow:
            dataflow_path = finding.get("dataflow_path", [])
            if dataflow_path:
                lines.append("**数据流追踪**:")
                lines.append("")

                for step in dataflow_path:
                    step_num = step.get("step", step.get("line", ""))
                    desc = step.get("description", "")
                    code = step.get("code_snippet", "")

                    # 显示步骤描述
                    if step_num:
                        lines.append(f"{step_num}. `{desc}`")
                    else:
                        lines.append(f"- `{desc}`")

                    # 显示代码片段
                    if code:
                        lines.append("   ```")
                        lines.append(f"   {code}")
                        lines.append("   ```")

                lines.append("")

                # 显示净化状态
                sanitizer = finding.get("sanitizer_found")
                sanitization_methods = finding.get("sanitization_methods", [])
                sanitized = finding.get("sanitized", False)

                if sanitization_methods or sanitized:
                    lines.append("**净化状态**: ✅ 已经过净化处理")
                    if sanitization_methods:
                        lines.append(f"   净化方法: {', '.join(sanitization_methods) if isinstance(sanitization_methods, list) else sanitization_methods}")
                else:
                    lines.append("**净化状态**: ❌ 未经过任何净化处理")

                lines.append("")

                # 显示危险函数
                dangerous_sinks = finding.get("dangerous_sinks", [])
                if dangerous_sinks:
                    lines.append(f"**危险函数**: {', '.join(dangerous_sinks) if isinstance(dangerous_sinks, list) else dangerous_sinks}")

                # 显示风险等级
                risk_level = finding.get("risk_level", "")
                if risk_level:
                    risk_icons = {"high": "🔴 HIGH", "medium": "🟠 MEDIUM", "low": "🟡 LOW", "none": "🟢 NONE"}
                    lines.append(f"**风险等级**: {risk_icons.get(risk_level, risk_level.upper())}")

                lines.append("")

        # 描述
        description = finding.get("description", "")
        if description:
            lines.append(f"**描述**: {description}")
            lines.append("")

        # 验证结果
        confidence = finding.get("confidence", 0)
        verdict = finding.get("verdict", "unknown")
        if verdict == "confirmed":
            verdict_text = "确认漏洞"
        elif verdict == "false_positive":
            verdict_text = "误报"
        else:
            verdict_text = "不确定"

        lines.append(f"**验证结果**: {verdict_text} (置信度: {confidence:.2f})")
        lines.append("")

        # 修复建议
        suggestion = finding.get("suggestion", "")
        if suggestion:
            lines.append("**修复建议**:")
            lines.append(f"```")
            lines.append(suggestion)
            lines.append(f"```")
            lines.append("")

        return lines

    def _format_finding_en(self, finding: Dict[str, Any], index: int) -> List[str]:
        """Format a single finding (English)"""
        lines = []

        # Severity and title
        severity = finding.get("assessed_severity", finding.get("severity", "medium"))
        title = finding.get("title", "Unknown Vulnerability")

        severity_label = {
            "critical": "[CRITICAL]",
            "high": "[HIGH]",
            "medium": "[MEDIUM]",
            "low": "[LOW]",
        }.get(severity, f"[{severity.upper()}]")

        lines.append(f"### {severity_label} {title}")
        lines.append("")

        # Location
        file_path = finding.get("file_path", "")
        line_start = finding.get("line_start", finding.get("line", 0))
        line_end = finding.get("line_end", line_start)

        if file_path:
            lines.append(f"**Location**: `{file_path}:{line_start}-{line_end}`")
            lines.append("")

        # Code snippet
        if self._include_code_snippets:
            code_snippet = finding.get("code_snippet", "")
            if code_snippet:
                lines.append("**Code Snippet**:")
                lines.append("```")
                lines.append(code_snippet)
                lines.append("```")
                lines.append("")

        # Data flow
        if self._include_dataflow:
            dataflow_path = finding.get("dataflow_path", [])
            if dataflow_path:
                lines.append("**Data Flow Trace**:")
                lines.append("")

                for step in dataflow_path:
                    step_num = step.get("step", step.get("line", ""))
                    desc = step.get("description", "")
                    code = step.get("code_snippet", "")

                    # Display step description
                    if step_num:
                        lines.append(f"{step_num}. `{desc}`")
                    else:
                        lines.append(f"- `{desc}`")

                    # Display code snippet
                    if code:
                        lines.append("   ```")
                        lines.append(f"   {code}")
                        lines.append("   ```")

                lines.append("")

                # Display sanitization status
                sanitization_methods = finding.get("sanitization_methods", [])
                sanitized = finding.get("sanitized", False)

                if sanitization_methods or sanitized:
                    lines.append("**Sanitization**: ✅ Sanitized")
                    if sanitization_methods:
                        methods = ', '.join(sanitization_methods) if isinstance(sanitization_methods, list) else sanitization_methods
                        lines.append(f"   Methods: {methods}")
                else:
                    lines.append("**Sanitization**: ❌ Not sanitized")

                lines.append("")

                # Display dangerous sinks
                dangerous_sinks = finding.get("dangerous_sinks", [])
                if dangerous_sinks:
                    sinks = ', '.join(dangerous_sinks) if isinstance(dangerous_sinks, list) else dangerous_sinks
                    lines.append(f"**Dangerous Sinks**: {sinks}")

                # Display risk level
                risk_level = finding.get("risk_level", "")
                if risk_level:
                    risk_labels = {"high": "🔴 HIGH", "medium": "🟠 MEDIUM", "low": "🟡 LOW", "none": "🟢 NONE"}
                    lines.append(f"**Risk Level**: {risk_labels.get(risk_level, risk_level.upper())}")

                lines.append("")

        # Description
        description = finding.get("description", "")
        if description:
            lines.append(f"**Description**: {description}")
            lines.append("")

        # Verification result
        confidence = finding.get("confidence", 0)
        lines.append(f"**Verification**: Confirmed (confidence: {confidence:.2f})")
        lines.append("")

        # Suggestion
        suggestion = finding.get("suggestion", "")
        if suggestion:
            lines.append("**Recommendation**:")
            lines.append(f"```")
            lines.append(suggestion)
            lines.append(f"```")
            lines.append("")

        return lines

    def save_report(
        self,
        report: str,
        output_path: str,
    ) -> None:
        """
        保存报告到文件

        Args:
            report: 报告内容
            output_path: 输出文件路径
        """
        # 确保目录存在
        output_dir = os.path.dirname(output_path)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)

        # 写入文件
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report)

    def generate_summary(
        self,
        statistics: Dict[str, Any],
        execution_times: Optional[Dict[str, float]] = None,
    ) -> str:
        """
        生成执行摘要

        Args:
            statistics: 统计信息
            execution_times: 各阶段执行时间

        Returns:
            摘要字符串
        """
        lines = [
            "## 审计执行摘要",
            "",
        ]

        # 总体统计
        total_findings = statistics.get("total_findings", 0)
        by_severity = statistics.get("by_severity", {})

        lines.append(f"发现漏洞: {total_findings} 个")
        lines.append("")

        if by_severity:
            lines.append("按严重程度分布:")
            for sev in ["critical", "high", "medium", "low"]:
                count = by_severity.get(sev, 0)
                if count > 0:
                    lines.append(f"- {sev.upper()}: {count} 个")
            lines.append("")

        # 执行时间
        if execution_times:
            lines.append("各阶段执行时间:")
            total_time = 0
            for stage, time_val in execution_times.items():
                stage_name = {
                    "recon": "侦察",
                    "analysis": "分析",
                    "verification": "验证",
                }.get(stage, stage)
                lines.append(f"- {stage_name}: {time_val:.2f}s")
                total_time += time_val
            lines.append(f"- **总计**: {total_time:.2f}s")
            lines.append("")

        return "\n".join(lines)


__all__ = ["ReportGenerator"]