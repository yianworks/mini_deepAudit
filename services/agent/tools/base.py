"""
Agent 工具基类

定义工具接口和执行结果格式
"""
import asyncio
import json
import logging
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Type
from dataclasses import dataclass, field
from pydantic import BaseModel

logger = logging.getLogger(__name__)


@dataclass
class ToolResult:
    """
    工具执行结果

    统一的工具返回格式
    """

    success: bool
    data: Any = None
    error: Optional[str] = None
    duration_ms: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "success": self.success,
            "data": self.data,
            "error": self.error,
            "duration_ms": self.duration_ms,
            "metadata": self.metadata,
        }

    def to_string(self, max_length: int = 5000) -> str:
        """
        转换为字符串（用于 LLM 输出）

        Args:
            max_length: 最大长度限制

        Returns:
            格式化的结果字符串
        """
        if not self.success:
            return f"错误: {self.error}"

        if isinstance(self.data, str):
            result = self.data
        elif isinstance(self.data, (dict, list)):
            result = json.dumps(self.data, ensure_ascii=False, indent=2)
        else:
            result = str(self.data)

        if len(result) > max_length:
            result = result[:max_length] + f"\n... (已截断，共 {len(result)} 字符)"

        return result


class AgentTool(ABC):
    """
    Agent 工具基类

    所有工具需要继承此类并实现必要的方法

    工具执行流程：
    1. Agent 调用 execute()
    2. execute() 调用 _execute() 并包装结果
    3. 返回 ToolResult
    """

    def __init__(self):
        self._call_count = 0
        self._total_duration_ms = 0

    @property
    @abstractmethod
    def name(self) -> str:
        """工具名称（唯一标识符）"""
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        """
        工具描述（用于 Agent 理解工具功能）

        格式建议：
        "工具功能描述。

        Args:
            param1: 参数1说明
            param2: 参数2说明

        Returns:
            返回值说明

        Example:
            使用示例
        "
        """
        pass

    @property
    def args_schema(self) -> Optional[Type[BaseModel]]:
        """
        参数 Schema（Pydantic 模型）

        Returns:
            Pydantic BaseModel 类，用于参数验证
        """
        return None

    @abstractmethod
    async def _execute(self, **kwargs) -> ToolResult:
        """
        执行工具（子类实现）

        Args:
            **kwargs: 工具参数

        Returns:
            ToolResult 对象
        """
        pass

    async def execute(self, **kwargs) -> ToolResult:
        """
        执行工具（带计时和日志）

        Args:
            **kwargs: 工具参数

        Returns:
            ToolResult 对象
        """
        start_time = time.time()

        try:
            logger.debug(f"Tool '{self.name}' executing with args: {kwargs}")
            result = await self._execute(**kwargs)

        except Exception as e:
            logger.error(f"Tool '{self.name}' error: {e}", exc_info=True)
            error_msg = str(e)
            result = ToolResult(
                success=False,
                data=f"工具执行异常: {error_msg}",
                error=error_msg,
            )

        duration_ms = int((time.time() - start_time) * 1000)
        result.duration_ms = duration_ms

        self._call_count += 1
        self._total_duration_ms += duration_ms

        logger.debug(
            f"Tool '{self.name}' completed in {duration_ms}ms, "
            f"success={result.success}"
        )

        return result

    @property
    def stats(self) -> Dict[str, Any]:
        """
        工具使用统计

        Returns:
            统计信息字典
        """
        return {
            "name": self.name,
            "call_count": self._call_count,
            "total_duration_ms": self._total_duration_ms,
            "avg_duration_ms": self._total_duration_ms // max(1, self._call_count),
        }

    def get_function_description(self) -> Dict[str, Any]:
        """
        获取工具的函数描述（用于 OpenAI Function Calling）

        Returns:
            函数描述字典
        """
        func_desc: Dict[str, Any] = {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
            }
        }

        # 添加参数 schema
        if self.args_schema:
            func_desc["function"]["parameters"] = self.args_schema.model_json_schema()

        return func_desc

    def reset_stats(self) -> None:
        """重置统计信息"""
        self._call_count = 0
        self._total_duration_ms = 0


class ToolRegistry:
    """
    工具注册中心

    管理所有可用工具，支持动态注册和查询
    """

    def __init__(self):
        self._tools: Dict[str, AgentTool] = {}
        self._lock = asyncio.Lock()

    async def register(self, tool: AgentTool) -> None:
        """
        注册工具

        Args:
            tool: 工具实例
        """
        async with self._lock:
            if tool.name in self._tools:
                logger.warning(f"Tool '{tool.name}' already registered, replacing...")
            self._tools[tool.name] = tool
            logger.info(f"Tool '{tool.name}' registered")

    async def unregister(self, tool_name: str) -> None:
        """
        注销工具

        Args:
            tool_name: 工具名称
        """
        async with self._lock:
            if tool_name in self._tools:
                del self._tools[tool_name]
                logger.info(f"Tool '{tool_name}' unregistered")

    def get(self, tool_name: str) -> Optional[AgentTool]:
        """
        获取工具

        Args:
            tool_name: 工具名称

        Returns:
            工具实例，不存在返回 None
        """
        return self._tools.get(tool_name)

    def list_all(self) -> List[str]:
        """
        列出所有工具名称

        Returns:
            工具名称列表
        """
        return list(self._tools.keys())

    def get_all_tools(self) -> Dict[str, AgentTool]:
        """
        获取所有工具

        Returns:
            工具字典
        """
        return self._tools.copy()

    def get_function_descriptions(self) -> List[Dict[str, Any]]:
        """
        获取所有工具的函数描述（用于 OpenAI Function Calling）

        Returns:
            函数描述列表
        """
        return [tool.get_function_description() for tool in self._tools.values()]

    def get_tools_description(self) -> str:
        """
        生成工具描述文本（用于 prompt）

        Returns:
            格式化的工具描述文本
        """
        lines = ["## 可用工具\n"]
        for name, tool in self._tools.items():
            lines.append(f"### {name}")
            lines.append(tool.description)
            lines.append("")

        return "\n".join(lines)

    def get_stats(self) -> List[Dict[str, Any]]:
        """
        获取所有工具的统计信息

        Returns:
            统计信息列表
        """
        return [tool.stats for tool in self._tools.values()]

    async def execute_tool(
        self,
        tool_name: str,
        **kwargs
    ) -> ToolResult:
        """
        执行指定工具

        Args:
            tool_name: 工具名称
            **kwargs: 工具参数

        Returns:
            ToolResult 对象
        """
        tool = self.get(tool_name)
        if not tool:
            return ToolResult(
                success=False,
                error=f"工具 '{tool_name}' 不存在。可用工具: {self.list_all()}"
            )

        return await tool.execute(**kwargs)

    def clear(self) -> None:
        """清空所有工具"""
        self._tools.clear()
        logger.info("Tool registry cleared")


# 全局工具注册表实例

tool_registry = ToolRegistry()
