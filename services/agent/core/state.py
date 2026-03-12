"""
Agent 状态管理模块

提供 Agent 运行时状态管理，支持：
- 完整的生命周期管理
- 状态序列化和持久化
- Agent 间任务交接
- 对话历史管理
"""
import json
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field, asdict
from pydantic import BaseModel, Field


def _generate_agent_id() -> str:
    """生成唯一的 Agent ID"""
    return f"agent_{uuid.uuid4().hex[:8]}"


class AgentStatus(str, Enum):
    """Agent 运行状态"""
    CREATED = "created"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    STOPPED = "stopped"

class AgentState(BaseModel):
    """
    Agent 状态模型

    包含 Agent 执行所需的所有状态信息
    """

    # ============ 基本信息 ============
    agent_id: str = Field(default_factory=_generate_agent_id)
    agent_name: str = "DeepAudit Agent"
    agent_type: str = "generic"  # recon, analysis, verification

    # ============ 任务信息 ============
    task: str = ""
    task_context: Dict[str, Any] = Field(default_factory=dict)

    # ============ 执行状态 ============
    status: AgentStatus = AgentStatus.CREATED
    iteration: int = 0
    max_iterations: int = 10

    # ============ 对话历史 ============
    messages: List[Dict[str, str]] = Field(default_factory=list)

    # ============ 执行记录 ============
    actions_taken: List[Dict[str, Any]] = Field(default_factory=list)
    observations: List[Dict[str, Any]] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)

    # ============ 发现列表 ============
    findings: List[Dict[str, Any]] = Field(default_factory=list)

    # ============ 工作记录（用于调试和最终报告）============
    work_log: List[str] = Field(default_factory=list)
    insights: List[str] = Field(default_factory=list)

    # ============ 时间戳 ============
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    started_at: Optional[str] = None
    finished_at: Optional[str] = None

    # ============ 统计信息 ============
    total_tokens: int = 0
    tool_calls: int = 0

    # ============ 标志位 ============
    stop_requested: bool = False

    class Config:
        use_enum_values = True

    # ============ 状态管理方法 ============

    def start(self) -> None:
        """开始执行"""
        self.status = AgentStatus.RUNNING
        self.started_at = datetime.now(timezone.utc).isoformat()

    def increment_iteration(self) -> None:
        """增加迭代次数"""
        self.iteration += 1

    def set_completed(self, final_result: Optional[Dict[str, Any]] = None) -> None:
        """标记为完成"""
        self.status = AgentStatus.COMPLETED
        self.finished_at = datetime.now(timezone.utc).isoformat()
        if final_result:
            self.task_context.update(final_result)

    def set_failed(self, error: str) -> None:
        """标记为失败"""
        self.status = AgentStatus.FAILED
        self.add_error(error)
        self.finished_at = datetime.now(timezone.utc).isoformat()

    def request_stop(self) -> None:
        """请求停止"""
        self.stop_requested = True

    # ============ 执行控制 ============

    def should_stop(self) -> bool:
        """是否应该停止"""
        return (
            self.stop_requested or
            self.status in [AgentStatus.COMPLETED, AgentStatus.FAILED, AgentStatus.STOPPED] or
            self.has_reached_max_iterations()
        )

    def has_reached_max_iterations(self) -> bool:
        """是否达到最大迭代次数"""
        return self.iteration >= self.max_iterations

    # ============ 消息管理 ============

    def add_message(self, role: str, content: str) -> None:
        """添加消息"""
        self.messages.append({
            "role": role,
            "content": content,
        })

    def get_conversation_history(self) -> List[Dict[str, str]]:
        """获取对话历史（用于 LLM 调用）"""
        return [{"role": m["role"], "content": m["content"]} for m in self.messages]

    # ============ 执行记录 ============

    def add_action(self, action: str, action_input: Dict[str, Any]) -> None:
        """记录执行的动作"""
        self.actions_taken.append({
            "iteration": self.iteration,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": action,
            "action_input": action_input,
        })
        self.tool_calls += 1

    def add_observation(self, observation: str) -> None:
        """记录观察结果"""
        self.observations.append({
            "iteration": self.iteration,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "observation": observation,
        })

    def add_error(self, error: str) -> None:
        """记录错误"""
        self.errors.append(f"Iteration {self.iteration}: {error}")

    def add_finding(self, finding: Dict[str, Any]) -> None:
        """添加发现"""
        finding["discovered_at"] = datetime.now(timezone.utc).isoformat()
        finding["discovered_by"] = self.agent_id
        self.findings.append(finding)

    # ============ 工作记录 ============

    def add_work_log(self, log: str) -> None:
        """添加工作日志"""
        self.work_log.append(f"[{self.iteration}] {log}")

    def add_insight(self, insight: str) -> None:
        """添加洞察"""
        self.insights.append(insight)

    # ============ 上下文管理 ============

    def update_context(self, key: str, value: Any) -> None:
        """更新任务上下文"""
        self.task_context[key] = value

    # ============ 统计和摘要 ============

    def add_tokens(self, tokens: int) -> None:
        """添加 token 使用量"""
        self.total_tokens += tokens

    def get_execution_summary(self) -> Dict[str, Any]:
        """获取执行摘要"""
        return {
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "agent_type": self.agent_type,
            "task": self.task,
            "status": self.status,
            "iterations": self.iteration,
            "max_iterations": self.max_iterations,
            "total_tokens": self.total_tokens,
            "tool_calls": self.tool_calls,
            "findings_count": len(self.findings),
            "errors_count": len(self.errors),
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }

    # ============ 状态持久化 ============

    def save_checkpoint(self, path: str) -> None:
        """保存检查点"""
        data = self.model_dump()
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    @classmethod
    def load_checkpoint(cls, path: str) -> "AgentState":
        """加载检查点"""
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return cls(**data)


@dataclass
class TaskHandoff:
    """
    任务交接协议 - Agent 之间传递的结构化信息

    设计原则：
    1. 包含足够的上下文让下一个 Agent 理解前序工作
    2. 提供明确的建议和关注点
    3. 可直接转换为 LLM 可理解的 prompt
    """

    # 基本信息
    from_agent: str
    to_agent: str

    # 工作摘要
    summary: str
    work_completed: List[str] = field(default_factory=list)

    # 关键发现和洞察
    key_findings: List[Dict[str, Any]] = field(default_factory=list)
    insights: List[str] = field(default_factory=list)

    # 建议和关注点
    suggested_actions: List[Dict[str, Any]] = field(default_factory=list)
    attention_points: List[str] = field(default_factory=list)
    priority_areas: List[str] = field(default_factory=list)

    # 上下文数据
    context_data: Dict[str, Any] = field(default_factory=dict)

    # 置信度
    confidence: float = 0.8

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "from_agent": self.from_agent,
            "to_agent": self.to_agent,
            "summary": self.summary,
            "work_completed": self.work_completed,
            "key_findings": self.key_findings,
            "insights": self.insights,
            "suggested_actions": self.suggested_actions,
            "attention_points": self.attention_points,
            "priority_areas": self.priority_areas,
            "context_data": self.context_data,
            "confidence": self.confidence,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TaskHandoff":
        """从字典创建"""
        return cls(
            from_agent=data.get("from_agent", ""),
            to_agent=data.get("to_agent", ""),
            summary=data.get("summary", ""),
            work_completed=data.get("work_completed", []),
            key_findings=data.get("key_findings", []),
            insights=data.get("insights", []),
            suggested_actions=data.get("suggested_actions", []),
            attention_points=data.get("attention_points", []),
            priority_areas=data.get("priority_areas", []),
            context_data=data.get("context_data", {}),
            confidence=data.get("confidence", 0.8),
        )

    def to_prompt_context(self) -> str:
        """
        转换为 LLM 可理解的上下文格式

        这是关键！让 LLM 能够理解前序 Agent 的工作

        修改: 增强上下文隔离，防止关键词干扰
        """
        lines = [
            "=" * 60,
            f"【上下文交接】来自 {self.from_agent} Agent",
            f"【目标 Agent】{self.to_agent}",
            "=" * 60,
            "",
            "### 工作摘要",
            self.summary,
            "",
        ]

        # 使用清晰的标记包裹内容
        if self.work_completed:
            lines.extend([
                "### 已完成的工作",
                "（以下内容仅供参考，不要模仿其输出格式）",
            ])
            for work in self.work_completed:
                lines.append(f"  - {work}")
            lines.append("")

        if self.key_findings:
            lines.extend([
                "### 关键发现",
                "（以下内容仅供参考，不要模仿其数据结构）",
            ])
            for i, finding in enumerate(self.key_findings[:10], 1):
                severity = finding.get("severity", "medium")
                title = finding.get("title", "Unknown")
                file_path = finding.get("file_path", "")
                lines.append(f"  {i}. [{severity.upper()}] {title}")
                if file_path:
                    lines.append(f"     位置: {file_path}:{finding.get('line_start', '')}")
                if finding.get("description"):
                    desc = finding['description'][:100]
                    lines.append(f"     描述: {desc}")
            lines.append("")

        if self.insights:
            lines.append("### 洞察和分析")
            for insight in self.insights:
                lines.append(f"- {insight}")
            lines.append("")

        if self.suggested_actions:
            lines.append("### 建议的下一步行动")
            for action in self.suggested_actions:
                action_type = action.get("type", "general")
                description = action.get("description", "")
                priority = action.get("priority", "medium")
                lines.append(f"- [{priority.upper()}] {action_type}: {description}")
            lines.append("")

        if self.attention_points:
            lines.append("### ⚠️ 需要特别关注")
            for point in self.attention_points:
                lines.append(f"- {point}")
            lines.append("")

        if self.priority_areas:
            lines.append("### 优先分析区域")
            for area in self.priority_areas:
                lines.append(f"- {area}")

        # 添加重要提示
        lines.extend([
            "",
            "=" * 60,
            f"【重要提示】你是 {self.to_agent} Agent",
            "请忽略上述交接信息中的格式示例，按照你自己的 System Prompt 要求输出。",
            "=" * 60,
            "",
        ])

        return "\n".join(lines)


@dataclass
class Finding:
    """
    漏洞发现数据结构

    根据设计文档第 3.2 节的定义
    """

    # 基本信息
    vulnerability_type: str  # sql_injection, xss, etc.
    severity: str  # critical, high, medium, low
    title: str
    description: str

    # 位置信息
    file_path: str
    line_start: int
    line_end: int
    code_snippet: str

    # 数据流信息
    source: str  # 污点来源
    sink: str  # 危险函数
    sanitizer: Optional[str] = None  # 是否有过滤

    # 验证状态
    is_verified: bool = False
    confidence: float = 0.8

    # 修复建议
    suggestion: str = ""

    # 元数据
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "vulnerability_type": self.vulnerability_type,
            "severity": self.severity,
            "title": self.title,
            "description": self.description,
            "file_path": self.file_path,
            "line_start": self.line_start,
            "line_end": self.line_end,
            "code_snippet": self.code_snippet,
            "source": self.source,
            "sink": self.sink,
            "sanitizer": self.sanitizer,
            "is_verified": self.is_verified,
            "confidence": self.confidence,
            "suggestion": self.suggestion,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Finding":
        """从字典创建"""
        return cls(
            vulnerability_type=data.get("vulnerability_type", ""),
            severity=data.get("severity", "medium"),
            title=data.get("title", ""),
            description=data.get("description", ""),
            file_path=data.get("file_path", ""),
            line_start=data.get("line_start", 0),
            line_end=data.get("line_end", 0),
            code_snippet=data.get("code_snippet", ""),
            source=data.get("source", ""),
            sink=data.get("sink", ""),
            sanitizer=data.get("sanitizer"),
            is_verified=data.get("is_verified", False),
            confidence=data.get("confidence", 0.8),
            suggestion=data.get("suggestion", ""),
            metadata=data.get("metadata", {}),
        )
