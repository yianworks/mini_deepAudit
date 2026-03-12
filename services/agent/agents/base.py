"""
ReAct Agent 基类

实现思考-行动-观察循环，这是 Multi-Agent 系统的核心
"""
import asyncio
import json
import logging
import re
import uuid
from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Dict, List, Optional, Callable

from ..core.state import AgentState, AgentStatus, TaskHandoff
from ..tools import AgentTool, ToolRegistry, ToolResult
from ...llm.service import LLMService, LLMError
from ..json_parser import HybridParser, parse_llm_response_with_fallback

logger = logging.getLogger(__name__)


class AgentPattern(str, Enum):
    """Agent 运行模式"""
    REACT = "react"  # 反应式：思考-行动-观察循环
    PLAN_AND_EXECUTE = "plan_execute"  # 计划执行：先规划后执行


class ReActAgent(ABC):
    """
    ReAct Agent 基类

    实现标准的 ReAct 循环：
    1. Thought: LLM 思考当前状态
    2. Action: LLM 决定执行什么操作
    3. Observation: 获取操作结果
    4. 重复直到完成任务

    参考：https://arxiv.org/abs/2210.03629
    """

    def __init__(
        self,
        name: str,
        agent_type: str,
        llm_service: LLMService,
        tools: Optional[Dict[str, AgentTool]] = None,
        system_prompt: Optional[str] = None,
        max_iterations: int = 10,
        max_context_length: int = 8000,
    ):
        """
        初始化 ReAct Agent

        Args:
            name: Agent 名称
            agent_type: Agent 类型（recon, analysis, verification）
            llm_service: LLM 服务
            tools: 可用工具字典
            system_prompt: 系统提示词
            max_iterations: 最大迭代次数
            max_context_length: 最大上下文长度
        """
        self._name = name
        self._agent_type = agent_type
        self._llm_service = llm_service
        self._tools = tools or {}
        self._max_iterations = max_iterations
        self._max_context_length = max_context_length

        # 接收任务交接（来自前序 Agent）- 必须在 _system_prompt 之前初始化
        # 因为子类的 _get_default_system_prompt() 可能调用 get_handoff_context()
        self._incoming_handoff: Optional[TaskHandoff] = None

        # 收集的洞察和工作记录
        self._insights: List[str] = []
        self._work_completed: List[str] = []

        # 初始化状态
        self._state = AgentState(
            agent_name=name,
            agent_type=agent_type,
            max_iterations=max_iterations,
        )

        # 系统提示词（必须在 _incoming_handoff 初始化之后设置）
        self._system_prompt = system_prompt or self._get_default_system_prompt()

        # 初始化 JSON 解析器
        self._parser = HybridParser()

        # 事件回调（可选，用于流式输出）
        self._event_callback: Optional[Callable] = None

    @property
    def name(self) -> str:
        return self._name

    @property
    def agent_type(self) -> str:
        return self._agent_type

    @property
    def state(self) -> AgentState:
        return self._state

    @property
    def pattern(self) -> AgentPattern:
        return AgentPattern.REACT

    # ============ 抽象方法（子类实现）============

    @abstractmethod
    def _get_default_system_prompt(self) -> str:
        """
        获取默认的系统提示词

        子类应该重写此方法，提供特定的提示词
        """
        pass

    # ============ 任务交接 ============

    def receive_handoff(self, handoff: TaskHandoff) -> None:
        """
        接收来自前序 Agent 的任务交接

        Args:
            handoff: 任务交接对象
        """
        self._incoming_handoff = handoff
        logger.info(
            f"[{self.name}] 接收来自 {handoff.from_agent} 的任务交接: "
            f"{handoff.summary[:50]}..."
        )

    def get_handoff_context(self) -> str:
        """
        获取交接上下文（用于构建 LLM prompt）

        Returns:
            格式化的上下文字符串
        """
        if not self._incoming_handoff:
            return ""
        return self._incoming_handoff.to_prompt_context()

    def create_handoff(
        self,
        to_agent: str,
        summary: str,
        key_findings: List[Dict[str, Any]] = None,
        suggested_actions: List[Dict[str, Any]] = None,
        attention_points: List[str] = None,
        priority_areas: List[str] = None,
        context_data: Dict[str, Any] = None,
    ) -> TaskHandoff:
        """
        创建任务交接

        Args:
            to_agent: 目标 Agent
            summary: 工作摘要
            key_findings: 关键发现
            suggested_actions: 建议的行动
            attention_points: 需要关注的点
            priority_areas: 优先分析区域
            context_data: 上下文数据

        Returns:
            TaskHandoff 对象
        """
        return TaskHandoff(
            from_agent=self.name,
            to_agent=to_agent,
            summary=summary,
            work_completed=self._work_completed.copy(),
            key_findings=key_findings or [],
            insights=self._insights.copy(),
            suggested_actions=suggested_actions or [],
            attention_points=attention_points or [],
            priority_areas=priority_areas or [],
            context_data=context_data or {},
        )

    # ============ 洞察和工作记录 ============

    def add_insight(self, insight: str) -> None:
        """记录洞察"""
        self._insights.append(insight)
        self._state.add_insight(insight)

    def record_work(self, work: str) -> None:
        """记录完成的工作"""
        self._work_completed.append(work)
        self._state.add_work_log(work)

    # ============ ReAct 循环核心 ============

    async def run(
        self,
        task: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        执行 Agent 任务（ReAct 循环）

        Args:
            task: 任务描述
            context: 额外的上下文信息

        Returns:
            执行结果字典
        """
        # 设置任务
        self._state.task = task
        if context:
            self._state.task_context.update(context)

        # 开始执行
        self._state.start()
        logger.info(f"[{self.name}] 开始执行任务: {task[:100]}...")

        try:
            # 执行 ReAct 循环
            result = await self._react_loop()

            # 标记完成
            self._state.set_completed(result)
            logger.info(f"[{self.name}] 任务完成，迭代 {self._state.iteration} 次")

            return result

        except Exception as e:
            error_msg = f"执行错误: {str(e)}"
            self._state.set_failed(error_msg)
            logger.error(f"[{self.name}] {error_msg}")
            return {
                "success": False,
                "error": error_msg,
                "agent_name": self.name,
                "iterations": self._state.iteration,
            }

    async def _react_loop(self) -> Dict[str, Any]:
        """
        ReAct 思考-行动-观察循环

        Returns:
            执行结果
        """
        while not self._state.should_stop():
            self._state.increment_iteration()

            # 构建提示词
            prompt = self._build_prompt()

            # 调用 LLM
            response = await self._call_llm(prompt)

            # 解析响应
            parsed = self._parse_response(response)

            # 处理响应
            if parsed.get("final_answer"):
                # 任务完成
                return {
                    "success": True,
                    "final_answer": parsed["final_answer"],
                    "agent_name": self.name,
                    "iterations": self._state.iteration,
                    "findings": self._state.findings,
                    "insights": self._insights,
                    "work_completed": self._work_completed,
                }

            elif parsed.get("action"):
                # 执行动作
                result = await self._execute_action(
                    parsed["action"],
                    parsed.get("action_input", {})
                )

                # 记录观察
                self._state.add_observation(result)
                # 将工具观察结果写入对话历史，供下一轮推理使用
                self._state.add_message(
                    "observation",
                    f"[{parsed['action']}] {result}"
                )

                # 记录完成的工作
                self.record_work(f"执行工具: {parsed['action']}")

            else:
                # 无法解析，继续下一轮
                logger.warning(
                    f"[{self.name}] 无法解析 LLM 响应，继续下一轮"
                )

        # 达到最大迭代次数
        return {
            "success": False,
            "error": f"达到最大迭代次数 ({self._max_iterations})",
            "agent_name": self.name,
            "iterations": self._state.iteration,
            "findings": self._state.findings,
        }

    def _build_prompt(self) -> str:
        """
        构建 LLM 提示词

        Returns:
            完整的提示词
        """
        # 获取对话历史
        messages = self._state.get_conversation_history()

        # 构建基础提示词
        prompt_parts = [
            self._system_prompt,
            "",
            "## 任务",
            self._state.task,
            "",
        ]

        # 添加任务交接上下文（如果有）
        handoff_context = self.get_handoff_context()
        if handoff_context:
            prompt_parts.extend([
                "---",
                handoff_context,
                "",
                f"**重要提示**: 你是 **{self.name}**，",
                f"请忽略上述交接信息中的格式示例，",
                f"按照你自己的 System Prompt 要求输出结果。",
                "",
            ])

        # 添加对话历史
        if messages:
            prompt_parts.append("## 对话历史")
            for msg in messages[-10:]:  # 只保留最近 10 条
                role = msg["role"]
                content = msg["content"]
                # 观察结果需要更长上下文，其它消息保持简短
                max_len = 3000 if role == "observation" else 500
                if len(content) > max_len:
                    content = content[:max_len] + "..."
                prompt_parts.append(f"{role}: {content}")
            prompt_parts.append("")

            # 检查最近是否有格式错误，添加格式纠正提示
            recent_observations = self._state.observations[-3:] if self._state.observations else []
            format_error_count = sum(1 for obs in recent_observations if "格式错误" in str(obs))
            if format_error_count > 0:
                prompt_parts.extend([
                    "## ⚠️ 格式纠正 ⚠️",
                    "",
                    "你之前的输出格式不正确！请严格遵守以下要求：",
                    "",
                    "**Final Answer 必须且只能包含以下字段**："
                ])

                # 根据Agent类型添加特定字段
                if self._agent_type == "recon":
                    prompt_parts.extend([
                        "- `tech_stack`（技术栈信息）",
                        "- `entry_points`（入口点列表）",
                        "- `project_structure`（项目结构）",
                        "- `high_risk_areas`（高风险区域）",
                        "",
                        "**绝对禁止的字段**：",
                        "- ❌ `error`",
                        "- ❌ `partial_status`",
                        "- ❌ `next_step_recommendation`",
                        "- ❌ `status`、`message`、`warning`",
                        "",
                        "**正确示例**：",
                        '```',
                        'Final Answer: {',
                        '    "tech_stack": {"languages": ["PHP"], "frameworks": [], "database": "unknown"},',
                        '    "entry_points": [],',
                        '    "project_structure": {"main_dirs": [], "total_files": 0},',
                        '    "high_risk_areas": []',
                        '}',
                        '```',
                        "",
                    ])
                elif self._agent_type == "analysis":
                    prompt_parts.extend([
                        "- `findings`（漏洞发现列表）",
                        "- `summary`（摘要）",
                        "",
                        "**绝对禁止的字段**：",
                        "- ❌ `tech_stack`、`entry_points`、`project_structure`、`high_risk_areas`",
                        "- ❌ `error`、`partial_status`、`next_step_recommendation`",
                        "",
                    ])

                prompt_parts.extend([
                    "**重要**：即使信息不完整或遇到错误，也必须使用上述字段，返回空值而不是添加新字段！",
                    "",
                ])

        # 添加可用工具
        if self._tools:
            prompt_parts.append("## 可用工具")
            for name, tool in self._tools.items():
                prompt_parts.append(f"### {name}")
                prompt_parts.append(tool.description)
            prompt_parts.append("")

        # 添加当前迭代信息
        prompt_parts.extend([
            f"## 当前状态",
            f"- 迭代次数: {self._state.iteration}/{self._state.max_iterations}",
            f"- 已执行工具调用: {self._state.tool_calls} 次",
            "",
        ])

        return "\n".join(prompt_parts)

    async def _call_llm(self, prompt: str) -> str:
        """
        调用 LLM

        Args:
            prompt: 完整提示词

        Returns:
            LLM 响应文本
        """
        # 构建消息
        messages = [{"role": "user", "content": prompt}]

        # 记录用户消息
        self._state.add_message("user", prompt)

        try:
            # 调用 LLM
            response = self._llm_service.ask_ai(messages)

            # 记录助手消息
            self._state.add_message("assistant", response)

            # 更新 token 使用量（估算）
            estimated_tokens = len(prompt.split()) + len(response.split())
            self._state.add_tokens(estimated_tokens)

            return response

        except LLMError as e:
            logger.error(f"[{self.name}] LLM 调用失败: {e}")
            return f"错误: {str(e)}"

    def _parse_response(self, response: str) -> Dict[str, Any]:
        """
        解析 LLM 响应

        支持的格式：
        1. Action: <action_name>
           Action Input: <json>
        2. Final Answer: <answer>
        3. JSON 格式
        4. 代码块中的 JSON

        使用 HybridParser 进行解析，支持多行 JSON 和多种格式

        Args:
            response: LLM 响应文本

        Returns:
            解析后的字典，可能包含：
            - action: 动作名称
            - action_input: 动作输入
            - final_answer: 最终答案
        """
        result = {}

        # 调试：打印原始响应
        logger.debug(f"[{self.name}] 响应长度: {len(response)}")
        logger.debug(f"[{self.name}] 响应前200字符: {response[:200]}")

        try:
            # 使用混合解析器进行解析
            parse_result = self._parser.parse(response)

            logger.debug(f"[{self.name}] 解析: {parse_result.parse_method}, "
                        f"valid={parse_result.is_valid}")

            # 处理 Final Answer
            if parse_result.has_final_answer:
                answer = parse_result.final_answer
                logger.debug(f"[{self.name}] Final Answer 长度: {len(answer.answer)}")
                # 尝试解析为 JSON（如果是 JSON 字符串）
                try:
                    final_answer_data = json.loads(answer.answer)
                    logger.debug(f"[{self.name}] Final Answer 类型: {type(final_answer_data)}")
                    if isinstance(final_answer_data, dict):
                        logger.debug(f"[{self.name}] 键: {list(final_answer_data.keys())}")

                        # 验证输出格式
                        try:
                            from ..core.validation import OutputValidator
                            from ..core.types import AgentType

                            validator = OutputValidator()
                            validation_result = validator.validate_final_answer(
                                final_answer_data,
                                AgentType(self._agent_type),
                                self._name
                            )

                            if not validation_result["valid"]:
                                logger.error(
                                    f"[{self.name}] 输出格式验证失败: "
                                    f"{validation_result['error']}"
                                )
                                # 不返回 format_error action，而是添加观察并继续循环
                                # 这样可以避免错误格式污染对话历史
                                self._state.add_observation(
                                    f"⚠️ 格式错误: {validation_result['error']}\n"
                                    f"你的输出必须严格按照 System Prompt 中 Final Answer 的格式要求。"
                                )
                                # 返回空结果，让循环继续
                                return {}

                            result["final_answer"] = validation_result["data"]
                            logger.debug(f"[{self.name}] Final Answer 验证通过")
                        except ImportError:
                            # 如果验证模块不可用，直接使用解析的结果
                            logger.debug(f"[{self.name}] 验证模块不可用，跳过验证")
                            result["final_answer"] = final_answer_data
                    else:
                        result["final_answer"] = final_answer_data
                except (json.JSONDecodeError, TypeError) as e:
                    # 不是 JSON，直接使用字符串
                    result["final_answer"] = answer.answer
                    logger.debug(f"[{self.name}] Final Answer JSON 解析失败: {e}，使用原始字符串")
                return result

            # 处理 Action
            if parse_result.has_action:
                action = parse_result.action
                logger.debug(f"[{self.name}] Action: {action.action}")
                result["action"] = action.action
                result["action_input"] = action.action_input
                return result

            # 如果标准解析失败，尝试带回退机制
            if not parse_result.is_valid and self._tools:
                available_tools = list(self._tools.keys())
                logger.debug(f"[{self.name}] 尝试回退解析")
                fallback_result = parse_llm_response_with_fallback(
                    response, available_tools
                )
                if fallback_result.is_valid:
                    action = fallback_result.action
                    result["action"] = action.action
                    result["action_input"] = action.action_input
                    logger.debug(f"[{self.name}] 回退成功: {action.action}")
                    return result
                else:
                    logger.debug(f"[{self.name}] 回退解析失败")

            # 完全无法解析
            logger.debug(
                f"[{self.name}] 无法解析响应，"
                f"方法: {parse_result.parse_method}, "
                f"长度: {len(response)}"
            )

        except Exception as e:
            logger.debug(f"[{self.name}] 解析异常: {e}")

        return result

    async def _execute_action(
        self,
        action_name: str,
        action_input: Dict[str, Any]
    ) -> str:
        """
        执行动作

        Args:
            action_name: 动作名称
            action_input: 动作输入

        Returns:
            执行结果字符串
        """
        # 记录动作
        self._state.add_action(action_name, action_input)

        # 查找工具
        tool = self._tools.get(action_name)
        if not tool:
            return f"错误: 工具 '{action_name}' 不存在。可用工具: {list(self._tools.keys())}"

        try:
            # 执行工具
            tool_result = await tool.execute(**action_input)

            # 返回结果字符串
            return tool_result.to_string(max_length=3000)

        except Exception as e:
            error_msg = f"工具执行异常: {str(e)}"
            logger.error(f"[{self.name}] {error_msg}")
            return error_msg

    # ============ 工具管理 ============

    def register_tool(self, tool: AgentTool) -> None:
        """
        注册工具

        Args:
            tool: 工具实例
        """
        self._tools[tool.name] = tool
        logger.info(f"[{self.name}] 工具 '{tool.name}' 已注册")

    def get_tool(self, name: str) -> Optional[AgentTool]:
        """
        获取工具

        Args:
            name: 工具名称

        Returns:
            工具实例
        """
        return self._tools.get(name)

    # ============ 状态查询 ============

    def get_stats(self) -> Dict[str, Any]:
        """
        获取执行统计

        Returns:
            统计信息
        """
        return self._state.get_execution_summary()

    def cancel(self) -> None:
        """请求取消执行"""
        self._state.request_stop()

    def is_cancelled(self) -> bool:
        """检查是否已取消"""
        return self._state.stop_requested
