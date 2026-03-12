"""
示例工具集合

演示如何创建自定义工具
"""
import os
from typing import Optional
from pydantic import BaseModel, Field
from .base import AgentTool, ToolResult


class EchoInput(BaseModel):
    """Echo 工具的输入参数"""
    message: str = Field(description="要回显的消息")


class EchoTool(AgentTool):
    """
    简单的回显工具 - 用于测试

    将输入的消息原样返回
    """

    @property
    def name(self) -> str:
        return "echo"

    @property
    def description(self) -> str:
        return """回显工具 - 将输入的消息原样返回

Args:
    message: 要回显的消息

Returns:
    原样的输入消息

Example:
    echo(message="Hello") -> "Hello"
"""

    @property
    def args_schema(self) -> type[EchoInput]:
        return EchoInput

    async def _execute(self, **kwargs) -> ToolResult:
        message = kwargs.get("message", "")
        return ToolResult(
            success=True,
            data=message
        )


class GetTimeInput(BaseModel):
    """GetTime 工具的输入参数"""
    timezone: Optional[str] = Field(
        default=None,
        description="时区（可选），如 'Asia/Shanghai'"
    )


class GetTimeTool(AgentTool):
    """
    获取当前时间的工具
    """

    @property
    def name(self) -> str:
        return "get_time"

    @property
    def description(self) -> str:
        return """获取当前时间

Args:
    timezone: 可选的时区参数，如 'Asia/Shanghai'，默认使用本地时区

Returns:
    当前时间的 ISO 格式字符串

Example:
    get_time() -> "2025-01-15T10:30:00"
    get_time(timezone="Asia/Shanghai") -> "2025-01-15T18:30:00"
"""

    @property
    def args_schema(self) -> type[GetTimeInput]:
        return GetTimeInput

    async def _execute(self, **kwargs) -> ToolResult:
        from datetime import datetime, timezone

        tz = kwargs.get("timezone")
        if tz:
            try:
                import zoneinfo
                tz_info = zoneinfo.ZoneInfo(tz)
                now = datetime.now(tz_info)
            except Exception:
                now = datetime.now()
        else:
            now = datetime.now()

        return ToolResult(
            success=True,
            data=now.isoformat()
        )


class CalculatorInput(BaseModel):
    """计算器工具的输入参数"""
    expression: str = Field(
        description="数学表达式，如 '2 + 3 * 4'"
    )


class CalculatorTool(AgentTool):
    """
    简单的计算器工具

    执行基本的数学运算
    """

    @property
    def name(self) -> str:
        return "calculator"

    @property
    def description(self) -> str:
        return """执行基本数学运算

Args:
    expression: 数学表达式，支持 +, -, *, /, () 等运算符

Returns:
    计算结果

Example:
    calculator(expression="2 + 3 * 4") -> 14
    calculator(expression="(10 + 5) / 3") -> 5.0
"""

    @property
    def args_schema(self) -> type[CalculatorInput]:
        return CalculatorInput

    async def _execute(self, **kwargs) -> ToolResult:
        expression = kwargs.get("expression", "")

        try:
            # 仅允许安全的数学运算
            allowed_names = {}
            result = eval(expression, {"__builtins__": {}}, allowed_names)
            return ToolResult(
                success=True,
                data=str(result)
            )
        except Exception as e:
            return ToolResult(
                success=False,
                error=f"计算错误: {str(e)}"
            )


class ListFilesInput(BaseModel):
    """列出文件工具的输入参数"""
    path: str = Field(description="目录路径")
    pattern: Optional[str] = Field(
        default="*",
        description="文件匹配模式，如 '*.py'"
    )


class ListFilesTool(AgentTool):
    """
    列出目录文件的工具
    """

    @property
    def name(self) -> str:
        return "list_files"

    @property
    def description(self) -> str:
        return """列出指定目录下的文件

Args:
    path: 目录路径
    pattern: 文件匹配模式（可选），如 '*.py'，默认为 '*'

Returns:
    文件列表，每行一个文件路径

Example:
    list_files(path="/home/user/project", pattern="*.py")
    -> 列出所有 Python 文件
"""

    @property
    def args_schema(self) -> type[ListFilesInput]:
        return ListFilesInput

    async def _execute(self, **kwargs) -> ToolResult:
        path = kwargs.get("path", "")
        pattern = kwargs.get("pattern", "*")

        if not os.path.exists(path):
            return ToolResult(
                success=False,
                error=f"路径不存在: {path}"
            )

        if not os.path.isdir(path):
            return ToolResult(
                success=False,
                error=f"路径不是目录: {path}"
            )

        try:
            import glob
            search_pattern = os.path.join(path, pattern)
            files = glob.glob(search_pattern, recursive=False)

            # 过滤目录，只返回文件
            files = [f for f in files if os.path.isfile(f)]

            return ToolResult(
                success=True,
                data={
                    "path": path,
                    "pattern": pattern,
                    "files": files,
                    "count": len(files)
                }
            )
        except Exception as e:
            return ToolResult(
                success=False,
                error=f"列出文件错误: {str(e)}"
            )


# 导出所有示例工具
__all__ = [
    "EchoTool",
    "GetTimeTool",
    "CalculatorTool",
    "ListFilesTool",
]
