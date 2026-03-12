"""
文件操作工具

提供文件列表和文件读取功能，用于 Agent 分析项目结构
"""
import asyncio
import fnmatch
import logging
import os
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field

from .base import AgentTool, ToolResult

logger = logging.getLogger(__name__)


# ============================================================================
# 默认配置
# ============================================================================

# 默认排除的目录
DEFAULT_EXCLUDE_DIRS = {
    "node_modules", "vendor", "dist", "build", ".git",
    "__pycache__", ".pytest_cache", "coverage", ".nyc_output",
    ".vscode", ".idea", ".vs", "target", "venv", "env", ".venv",
    "site-packages", "egg-info",
}

# 默认排除的文件模式
DEFAULT_EXCLUDE_PATTERNS = [
    "*.pyc", "*.pyo", "*.pyd", "*.so", "*.dylib", "*.dll",
    "*.exe", "*.bin", "*.deb", "*.rpm",
    "*.jar", "*.war", "*.ear",
    "*.log", "*.sqlite", "*.db",
    "*.min.js", "*.min.css",
    "*.map", "*.lock",
    ".DS_Store", "Thumbs.db",
]


# ============================================================================
# 输入 Schema
# ============================================================================

class ListFilesInput(BaseModel):
    """列出文件输入参数"""
    directory: str = Field(
        default=".",
        description="目录路径（相对于项目根目录）"
    )
    pattern: Optional[str] = Field(
        default=None,
        description="文件名模式，如 *.py, *.js"
    )
    recursive: bool = Field(
        default=False,
        description="是否递归列出子目录"
    )
    max_files: int = Field(
        default=100,
        description="最大文件数"
    )


class ReadFileInput(BaseModel):
    """读取文件输入参数"""
    file_path: str = Field(
        description="文件路径（相对于项目根目录）"
    )
    start_line: Optional[int] = Field(
        default=None,
        description="起始行号（从1开始）"
    )
    end_line: Optional[int] = Field(
        default=None,
        description="结束行号"
    )
    max_lines: int = Field(
        default=500,
        description="最大返回行数"
    )


# ============================================================================
# ListFiles 工具
# ============================================================================

class ListFilesTool(AgentTool):
    """
    列出文件工具

    列出目录中的文件和子目录
    """

    def __init__(
        self,
        project_root: str,
        exclude_dirs: Optional[set] = None,
        exclude_patterns: Optional[List[str]] = None,
    ):
        """
        初始化工具

        Args:
            project_root: 项目根目录
            exclude_dirs: 要排除的目录集合
            exclude_patterns: 要排除的文件模式列表
        """
        super().__init__()
        self.project_root = os.path.abspath(project_root)
        self.exclude_dirs = exclude_dirs or DEFAULT_EXCLUDE_DIRS.copy()
        self.exclude_patterns = exclude_patterns or DEFAULT_EXCLUDE_PATTERNS.copy()

    @property
    def name(self) -> str:
        return "list_files"

    @property
    def description(self) -> str:
        return """列出目录中的文件和子目录。

使用场景:
- 了解项目结构
- 查找特定类型的文件
- 浏览目录内容

Args:
    directory: 目录路径（相对于项目根目录）
    pattern: 可选，文件名模式（如 *.py, *.js）
    recursive: 是否递归列出子目录
    max_files: 最大文件数

注意:
- 自动排除常见的构建和缓存目录
- 结果显示相对路径
"""

    @property
    def args_schema(self):
        return ListFilesInput

    def _should_exclude_dir(self, dir_name: str) -> bool:
        """检查目录是否应该被排除"""
        return dir_name in self.exclude_dirs

    def _should_exclude_file(self, file_name: str, file_path: str) -> bool:
        """检查文件是否应该被排除"""
        for pattern in self.exclude_patterns:
            if fnmatch.fnmatch(file_name, pattern):
                return True
            # 检查相对路径
            rel_path = os.path.relpath(file_path, self.project_root)
            if fnmatch.fnmatch(rel_path, pattern):
                return True
        return False

    async def _execute(
        self,
        directory: str = ".",
        pattern: Optional[str] = None,
        recursive: bool = False,
        max_files: int = 100,
        **kwargs
    ) -> ToolResult:
        """执行文件列表"""
        try:
            # 构建目标目录路径
            target_dir = os.path.abspath(os.path.join(self.project_root, directory))

            # 安全检查：防止访问项目目录外
            if not target_dir.startswith(self.project_root):
                return ToolResult(
                    success=False,
                    error=f"安全错误：不允许访问项目目录外的路径: {directory}"
                )

            # 检查目录是否存在
            if not os.path.exists(target_dir):
                return ToolResult(
                    success=False,
                    error=f"目录不存在: {directory}"
                )

            if not os.path.isdir(target_dir):
                return ToolResult(
                    success=False,
                    error=f"不是目录: {directory}"
                )

            # 收集文件和目录
            files = []
            dirs = []

            if recursive:
                # 递归遍历
                for root, dirnames, filenames in os.walk(target_dir):
                    # 排除指定目录
                    dirnames[:] = [
                        d for d in dirnames
                        if not self._should_exclude_dir(d)
                    ]

                    for filename in filenames:
                        # 检查文件模式
                        if pattern and not fnmatch.fnmatch(filename, pattern):
                            continue

                        file_path = os.path.join(root, filename)
                        if self._should_exclude_file(filename, file_path):
                            continue

                        rel_path = os.path.relpath(file_path, self.project_root)
                        files.append(rel_path)

                        if len(files) >= max_files:
                            break

                    if len(files) >= max_files:
                        break
            else:
                # 非递归，只列出当前目录
                try:
                    items = os.listdir(target_dir)
                except PermissionError:
                    items = []

                for item in items:
                    item_path = os.path.join(target_dir, item)

                    if os.path.isdir(item_path):
                        if self._should_exclude_dir(item):
                            continue
                        rel_path = os.path.relpath(item_path, self.project_root)
                        dirs.append(rel_path + "/")
                    else:
                        if pattern and not fnmatch.fnmatch(item, pattern):
                            continue
                        if self._should_exclude_file(item, item_path):
                            continue
                        rel_path = os.path.relpath(item_path, self.project_root)
                        files.append(rel_path)

            # 格式化输出
            output_parts = [f"📁 目录: {directory or '.'}\n"]

            if dirs:
                output_parts.append("子目录:")
                for d in sorted(dirs)[:30]:
                    output_parts.append(f"  📂 {d}")
                if len(dirs) > 30:
                    output_parts.append(f"  ... 还有 {len(dirs) - 30} 个目录")

            if files:
                output_parts.append(f"\n文件 ({len(files)}):")
                for f in sorted(files):
                    output_parts.append(f"  📄 {f}")

            if not files and not dirs:
                output_parts.append("（空目录）")

            if len(files) >= max_files:
                output_parts.append(f"\n... 结果已截断（最大 {max_files} 个文件）")

            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    "directory": directory,
                    "file_count": len(files),
                    "dir_count": len(dirs),
                    "recursive": recursive,
                }
            )

        except Exception as e:
            logger.error(f"list_files 错误: {e}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"列出文件失败: {str(e)}"
            )


# ============================================================================
# ReadFile 工具
# ============================================================================

class ReadFileTool(AgentTool):
    """
    读取文件工具

    读取项目中的文件内容
    """

    def __init__(
        self,
        project_root: str,
        exclude_patterns: Optional[List[str]] = None,
    ):
        """
        初始化工具

        Args:
            project_root: 项目根目录
            exclude_patterns: 排除的文件模式
        """
        super().__init__()
        self.project_root = os.path.abspath(project_root)
        self.exclude_patterns = exclude_patterns or DEFAULT_EXCLUDE_PATTERNS.copy()

    @property
    def name(self) -> str:
        return "read_file"

    @property
    def description(self) -> str:
        return """读取项目中的文件内容。

使用场景:
- 查看完整的源代码文件
- 查看特定行范围的代码
- 获取配置文件内容
- 分析代码逻辑

Args:
    file_path: 文件路径（相对于项目根目录）
    start_line: 可选，起始行号（从1开始）
    end_line: 可选，结束行号
    max_lines: 最大返回行数（默认500）

注意:
- 大文件（>1MB）需要指定行范围
- 自动检测文件语言进行语法高亮
- 结果包含行号便于定位
"""

    @property
    def args_schema(self):
        return ReadFileInput

    @staticmethod
    def _read_file_lines_sync(file_path: str, start_idx: int, end_idx: int) -> tuple:
        """同步读取文件指定行范围"""
        selected_lines = []
        total_lines = 0

        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            for i, line in enumerate(f):
                total_lines = i + 1
                if i >= start_idx and i < end_idx:
                    selected_lines.append(line)
                elif i >= end_idx:
                    # 对于大文件，估算剩余行数后退出
                    if i < end_idx + 1000:
                        continue
                    else:
                        break

        return selected_lines, total_lines

    @staticmethod
    def _read_all_lines_sync(file_path: str) -> List[str]:
        """同步读取文件所有行"""
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            return f.readlines()

    def _detect_language(self, file_path: str) -> str:
        """检测文件语言"""
        ext = os.path.splitext(file_path)[1].lower()
        language_map = {
            ".py": "python",
            ".js": "javascript",
            ".ts": "typescript",
            ".jsx": "jsx",
            ".tsx": "tsx",
            ".java": "java",
            ".go": "go",
            ".rs": "rust",
            ".cpp": "cpp",
            ".cc": "cpp",
            ".cxx": "cpp",
            ".c": "c",
            ".cs": "csharp",
            ".php": "php",
            ".rb": "ruby",
            ".swift": "swift",
            ".kt": "kotlin",
            ".scala": "scala",
            ".sh": "bash",
            ".bash": "bash",
            ".zsh": "zsh",
            ".fish": "fish",
            ".sql": "sql",
            ".html": "html",
            ".htm": "html",
            ".css": "css",
            ".scss": "scss",
            ".sass": "sass",
            ".less": "less",
            ".xml": "xml",
            ".json": "json",
            ".yaml": "yaml",
            ".yml": "yaml",
            ".toml": "toml",
            ".ini": "ini",
            ".cfg": "ini",
            ".conf": "conf",
            ".md": "markdown",
            ".markdown": "markdown",
            ".txt": "text",
            ".dockerfile": "dockerfile",
        }
        return language_map.get(ext, "text")

    async def _execute(
        self,
        file_path: str,
        start_line: Optional[int] = None,
        end_line: Optional[int] = None,
        max_lines: int = 500,
        **kwargs
    ) -> ToolResult:
        """执行文件读取"""
        try:
            # 构建完整文件路径
            full_path = os.path.abspath(os.path.join(self.project_root, file_path))

            # 安全检查：防止路径遍历
            if not full_path.startswith(self.project_root):
                return ToolResult(
                    success=False,
                    error=f"安全错误：不允许访问项目目录外的文件: {file_path}"
                )

            # 检查文件是否存在
            if not os.path.exists(full_path):
                return ToolResult(
                    success=False,
                    error=f"文件不存在: {file_path}"
                )

            # 检查是否是文件
            if not os.path.isfile(full_path):
                return ToolResult(
                    success=False,
                    error=f"不是文件: {file_path}"
                )

            # 检查文件大小
            file_size = os.path.getsize(full_path)
            is_large_file = file_size > 1024 * 1024  # 1MB

            # 大文件需要指定行范围
            if is_large_file and start_line is None and end_line is None:
                return ToolResult(
                    success=False,
                    error=f"文件过大 ({file_size / 1024:.1f}KB)，请指定 start_line 和 end_line 读取部分内容"
                )

            # 读取文件
            if is_large_file:
                # 计算行范围
                start_idx = max(0, (start_line or 1) - 1)
                end_idx = end_line if end_line else start_idx + max_lines

                # 异步读取大文件的指定范围
                selected_lines, total_lines = await asyncio.to_thread(
                    self._read_file_lines_sync,
                    full_path,
                    start_idx,
                    end_idx
                )
                end_idx = min(end_idx, start_idx + len(selected_lines))
            else:
                # 异步读取小文件
                lines = await asyncio.to_thread(
                    self._read_all_lines_sync,
                    full_path
                )
                total_lines = len(lines)

                # 计算行范围
                start_idx = max(0, (start_line or 1) - 1)
                if end_line is not None:
                    end_idx = min(total_lines, end_line)
                else:
                    end_idx = min(total_lines, start_idx + max_lines)

                # 截取指定行
                selected_lines = lines[start_idx:end_idx]

            # 添加行号
            numbered_lines = []
            for i, line in enumerate(selected_lines, start=start_idx + 1):
                numbered_lines.append(f"{i:4d}| {line.rstrip()}")

            content = '\n'.join(numbered_lines)

            # 检测语言
            language = self._detect_language(full_path)

            # 格式化输出
            output = f"📄 文件: {file_path}\n"
            output += f"行数: {start_idx + 1}-{end_idx} / {total_lines}\n"
            output += f"大小: {file_size} 字节\n\n"
            output += f"```{language}\n{content}\n```"

            if end_idx < total_lines:
                output += f"\n\n... 还有 {total_lines - end_idx} 行未显示"

            return ToolResult(
                success=True,
                data=output,
                metadata={
                    "file_path": file_path,
                    "total_lines": total_lines,
                    "start_line": start_idx + 1,
                    "end_line": end_idx,
                    "language": language,
                    "file_size": file_size,
                }
            )

        except Exception as e:
            logger.error(f"read_file 错误: {e}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"读取文件失败: {str(e)}"
            )


# ============================================================================
# 工厂函数
# ============================================================================

def create_file_tools(
    project_root: str,
    exclude_dirs: Optional[set] = None,
    exclude_patterns: Optional[List[str]] = None,
) -> Dict[str, AgentTool]:
    """
    创建所有文件工具

    Args:
        project_root: 项目根目录
        exclude_dirs: 要排除的目录集合
        exclude_patterns: 要排除的文件模式

    Returns:
        工具字典
    """
    tools = {}

    tools["list_files"] = ListFilesTool(
        project_root=project_root,
        exclude_dirs=exclude_dirs,
        exclude_patterns=exclude_patterns,
    )

    tools["read_file"] = ReadFileTool(
        project_root=project_root,
        exclude_patterns=exclude_patterns,
    )

    return tools


__all__ = [
    "ListFilesTool",
    "ReadFileTool",
    "create_file_tools",
    "DEFAULT_EXCLUDE_DIRS",
    "DEFAULT_EXCLUDE_PATTERNS",
]
