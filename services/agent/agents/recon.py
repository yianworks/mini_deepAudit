"""
ReconAgent - 项目侦察专家

负责分析项目结构、识别技术栈、提取入口点和标注高风险区域
"""
import asyncio
import logging
import os
from typing import Any, Dict, List, Optional

from .base import ReActAgent
from ..core.state import AgentState
from ...llm.service import LLMService
from ..tools import AgentTool
from ..prompts import build_recon_prompt

logger = logging.getLogger(__name__)


class ReconAgent(ReActAgent):
    """
    侦察 Agent - 项目侦察专家

    负责对项目进行初步侦察，收集基本信息
    """

    def __init__(
        self,
        llm_service: LLMService,
        project_root: str,
        tools: Optional[Dict[str, AgentTool]] = None,
        max_iterations: int = 30,
        max_context_length: int = 8000,
    ):
        """
        初始化 ReconAgent

        Args:
            llm_service: LLM 服务
            project_root: 项目根目录
            tools: 可用工具字典
            max_iterations: 最大迭代次数
            max_context_length: 最大上下文长度
        """
        self._project_root = project_root

        super().__init__(
            name="ReconAgent",
            agent_type="recon",
            llm_service=llm_service,
            tools=tools or {},
            max_iterations=max_iterations,
            max_context_length=max_context_length,
        )

        # 侦察结果
        self._tech_stack: Dict[str, Any] = {}
        self._entry_points: List[Dict[str, Any]] = []
        self._project_structure: Dict[str, Any] = {}
        self._high_risk_areas: List[Dict[str, Any]] = []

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
        return build_recon_prompt(
            project_path=self._project_root
        )

    def get_recon_results(self) -> Dict[str, Any]:
        """
        获取侦察结果

        Returns:
            侦察结果字典
        """
        return {
            "tech_stack": self._tech_stack,
            "entry_points": self._entry_points,
            "project_structure": self._project_structure,
            "high_risk_areas": self._high_risk_areas,
        }

    async def execute(
        self,
        task: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        执行侦察任务

        Args:
            task: 任务描述（可选，默认为标准侦察任务）
            context: 额外上下文（可选）

        Returns:
            侦察结果字典
        """
        # 设置默认任务
        if not task:
            task = (
                f"请对项目 {self._project_root} 进行侦察分析，"
                f"识别技术栈、入口点和高风险区域。"
            )

        # 执行 ReAct 循环
        result = await self.run(
            task=task,
            context=context or {}
        )

        # 提取结构化结果
        if result.get("success"):
            # 尝试从 final_answer 中解析结果
            structured_result = self._parse_recon_output(
                result.get("final_answer", "")
            )

            # 合并结果
            if structured_result:
                result.update({
                    "recon_data": structured_result,
                    "tech_stack": structured_result.get("tech_stack", {}),
                    "entry_points": structured_result.get("entry_points", []),
                    "project_structure": structured_result.get("project_structure", {}),
                    "high_risk_areas": structured_result.get("high_risk_areas", []),
                })
                # 更新内部状态
                self._tech_stack = result.get("tech_stack", {})
                self._entry_points = result.get("entry_points", [])
                self._project_structure = result.get("project_structure", {})
                self._high_risk_areas = result.get("high_risk_areas", [])

        return result

    def _parse_recon_output(self, output) -> Optional[Dict[str, Any]]:
        """
        解析侦察输出

        尝试从 LLM 输出中提取结构化的侦察结果

        Args:
            output: LLM 输出文本或已解析的字典

        Returns:
            解析后的结果字典，解析失败返回 None
        """
        import json
        import re

        # 如果 output 已经是字典（被 JSON 解析器解析过）
        if isinstance(output, dict):
            # 验证包含必要字段
            if any(key in output for key in [
                "tech_stack", "entry_points",
                "project_structure", "high_risk_areas"
            ]):
                return output
            # 如果不包含必要字段，返回 None
            return None

        # 尝试直接解析 JSON（如果 output 是字符串）
        try:
            # 清理可能的 markdown 代码块标记
            clean_output = str(output).strip()
            if clean_output.startswith("```"):
                # 移除代码块标记
                clean_output = re.sub(r'^```(?:json)?\s*', '', clean_output)
                clean_output = re.sub(r'\s*```\s*$', '', clean_output)

            # 尝试解析 JSON
            data = json.loads(clean_output)

            # 验证包含必要字段
            if any(key in data for key in [
                "tech_stack", "entry_points",
                "project_structure", "high_risk_areas"
            ]):
                return data

        except json.JSONDecodeError:
            pass

        # 尝试从文本中提取信息
        result = {}
        lines = output.split('\n')

        # 提取技术栈信息
        tech_keywords = {
            "languages": ["python", "javascript", "typescript", "java", "go", "rust", "php", "ruby"],
            "frameworks": ["flask", "django", "fastapi", "express", "react", "vue", "angular"],
            "database": ["sqlite", "mysql", "postgresql", "mongodb", "redis"],
        }

        for line in lines:
            line_lower = line.lower()
            for category, keywords in tech_keywords.items():
                if any(kw in line_lower for kw in keywords):
                    if category not in result:
                        result[category] = []

        return result if result else None

    async def quick_scan(self) -> Dict[str, Any]:
        """
        快速扫描项目（不使用 LLM）

        通过静态分析快速收集项目信息

        Returns:
            快速扫描结果
        """
        logger.info(f"[{self.name}] 开始快速扫描: {self._project_root}")

        result = {
            "tech_stack": {
                "languages": self._detect_languages(),
                "frameworks": self._detect_frameworks(),
                "database": self._detect_database(),
            },
            "project_structure": {
                "main_dirs": self._get_main_directories(),
                "total_files": self._count_files(),
            },
            "entry_points": self._find_entry_points(),
            "high_risk_areas": self._identify_risk_areas(),
            "scan_method": "quick_scan",
        }

        logger.info(f"[{self.name}] 快速扫描完成")
        return result

    def _detect_languages(self) -> List[str]:
        """检测项目使用的编程语言"""
        languages = set()

        # 常见文件扩展名映射
        extensions = {
            ".py": "python",
            ".js": "javascript",
            ".ts": "typescript",
            ".jsx": "javascript",
            ".tsx": "typescript",
            ".java": "java",
            ".go": "go",
            ".rs": "rust",
            ".php": "php",
            ".rb": "ruby",
            ".c": "c",
            ".cpp": "cpp",
            ".h": "c",
            ".cs": "csharp",
            ".swift": "swift",
            ".kt": "kotlin",
        }

        try:
            for root, _, files in os.walk(self._project_root):
                for filename in files:
                    ext = os.path.splitext(filename)[1].lower()
                    if ext in extensions:
                        languages.add(extensions[ext])

                        # 限制扫描深度
                        if root.count(os.sep) > self._project_root.count(os.sep) + 3:
                            continue

        except Exception as e:
            logger.warning(f"检测语言时出错: {e}")

        return sorted(list(languages))

    def _detect_frameworks(self) -> List[str]:
        """检测项目使用的框架"""
        frameworks = []

        # 检测 Python 框架
        python_frameworks = {
            "flask": ["from flask import", "import flask", "Flask("],
            "django": ["from django", "import django", "django."],
            "fastapi": ["from fastapi", "import fastapi", "FastAPI("],
            "tornado": ["from tornado", "import tornado"],
            "aiohttp": ["from aiohttp"],
        }

        # 检测 Node.js 框架
        js_frameworks = {
            "express": ["require('express')", "from 'express'", "import express"],
            "koa": ["require('koa')", "from 'koa'", "import koa"],
            "react": ["from 'react'", "import react", "from React"],
            "vue": ["from 'vue'", "import vue", "from Vue"],
        }

        try:
            # 检查 requirements.txt 或 package.json
            req_file = os.path.join(self._project_root, "requirements.txt")
            if os.path.exists(req_file):
                with open(req_file, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read().lower()
                    for framework, patterns in python_frameworks.items():
                        if any(p in content for p in patterns):
                            frameworks.append(framework)

            package_file = os.path.join(self._project_root, "package.json")
            if os.path.exists(package_file):
                with open(package_file, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read().lower()
                    for framework, patterns in js_frameworks.items():
                        if any(p in content for p in patterns):
                            frameworks.append(framework)

            # 检查主要源文件
            for root, _, files in os.walk(self._project_root):
                for filename in files:
                    if filename in ["app.py", "main.py", "server.py"]:
                        file_path = os.path.join(root, filename)
                        try:
                            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                                content = f.read()[:5000].lower()
                                for framework, patterns in python_frameworks.items():
                                    if any(p in content for p in patterns):
                                        if framework not in frameworks:
                                            frameworks.append(framework)
                        except Exception:
                            pass

                # 限制扫描深度
                if root.count(os.sep) > self._project_root.count(os.sep) + 2:
                    break

        except Exception as e:
            logger.warning(f"检测框架时出错: {e}")

        return sorted(list(set(frameworks)))

    def _detect_database(self) -> str:
        """检测数据库类型"""
        databases = {
            "sqlite": ["sqlite3", ".sqlite", ".db", ".sqlite3"],
            "mysql": ["mysql", "pymysql", "mysqldb"],
            "postgresql": ["postgres", "psycopg2", "pg8000"],
            "mongodb": ["pymongo", "mongoengine"],
            "redis": ["redis", "redis-py"],
        }

        detected = []

        try:
            # 检查配置文件
            for root, _, files in os.walk(self._project_root):
                for filename in files:
                    if filename.endswith((".txt", ".cfg", ".ini", ".conf", ".toml", ".yaml", ".yml")):
                        file_path = os.path.join(root, filename)
                        try:
                            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                                content = f.read().lower()
                                for db, patterns in databases.items():
                                    if any(p in content for p in patterns):
                                        if db not in detected:
                                            detected.append(db)
                        except Exception:
                            pass

                # 限制扫描深度
                if root.count(os.sep) > self._project_root.count(os.sep) + 2:
                    break

        except Exception as e:
            logger.warning(f"检测数据库时出错: {e}")

        return detected[0] if detected else "unknown"

    def _get_main_directories(self) -> List[str]:
        """获取主要目录"""
        main_dirs = []

        try:
            # 常见的主要目录
            common_dirs = [
                "src", "app", "lib", "core",
                "api", "routes", "controllers", "handlers",
                "models", "entities", "schemas",
                "services", "utils", "helpers",
                "config", "conf", "settings",
                "tests", "test", "spec",
                "public", "static", "assets",
                "scripts", "tools",
            ]

            for item in os.listdir(self._project_root):
                item_path = os.path.join(self._project_root, item)
                if os.path.isdir(item_path) and not item.startswith('.'):
                    main_dirs.append(item)

            # 排除常见的不重要目录
            exclude_dirs = {
                "node_modules", "__pycache__", ".git", "venv", "env",
                "dist", "build", "target", ".venv", "site-packages",
            }
            main_dirs = [d for d in main_dirs if d not in exclude_dirs]

        except Exception as e:
            logger.warning(f"获取目录时出错: {e}")

        return sorted(main_dirs)[:20]  # 最多返回20个

    def _count_files(self) -> int:
        """计算项目文件总数"""
        count = 0

        try:
            for root, _, files in os.walk(self._project_root):
                # 跳过隐藏目录和常见构建目录
                parts = root.split(os.sep)
                if any(p.startswith('.') or p in ['node_modules', '__pycache__', 'venv', 'env']
                       for p in parts):
                    continue

                count += len(files)

                # 限制扫描，避免超时
                if count > 10000:
                    break

        except Exception as e:
            logger.warning(f"统计文件时出错: {e}")

        return count

    def _find_entry_points(self) -> List[Dict[str, Any]]:
        """查找入口点"""
        entry_points = []

        try:
            # 常见入口文件
            entry_files = {
                "main.py": "主程序入口",
                "app.py": "Flask/FastAPI 应用入口",
                "server.py": "服务器入口",
                "index.js": "Node.js 入口",
                "app.js": "前端应用入口",
                "manage.py": "Django 管理入口",
                "wsgi.py": "WSGI 入口",
                "__init__.py": "包初始化",
            }

            # Web 应用特定目录
            web_dirs = ["routes", "api", "views", "controllers", "handlers"]

            for root, dirs, files in os.walk(self._project_root):
                # 检查入口文件
                for filename in files:
                    if filename in entry_files:
                        rel_path = os.path.relpath(
                            os.path.join(root, filename),
                            self._project_root
                        )
                        entry_points.append({
                            "type": "main",
                            "file": rel_path,
                            "description": entry_files[filename]
                        })

                # 检查 Web 目录
                for dirname in dirs:
                    if dirname in web_dirs:
                        rel_path = os.path.relpath(
                            os.path.join(root, dirname),
                            self._project_root
                        )
                        entry_points.append({
                            "type": "web",
                            "directory": rel_path,
                            "description": f"{dirname} 目录"
                        })

                # 限制扫描深度
                if root.count(os.sep) > self._project_root.count(os.sep) + 2:
                    break

        except Exception as e:
            logger.warning(f"查找入口点时出错: {e}")

        return entry_points[:20]  # 最多返回20个

    def _identify_risk_areas(self) -> List[Dict[str, Any]]:
        """识别高风险区域"""
        risk_areas = []

        # 高风险文件和目录
        risk_patterns = {
            "用户认证": [
                "auth.py", "authentication.py", "login.py", "signin.py",
                "user.py", "account.py", "session.py", "jwt.py", "token.py",
                "auth", "authentication", "login", "users", "accounts"
            ],
            "数据库操作": [
                "database.py", "db.py", "models.py", "model.py", "schema.py",
                "query.py", "queries.py", "repository.py", "dao.py",
                "database", "models", "db", "queries"
            ],
            "文件操作": [
                "file.py", "files.py", "upload.py", "download.py",
                "storage.py", "media.py", "attachment.py",
                "file", "upload", "download", "storage", "media"
            ],
            "命令执行": [
                "exec.py", "execute.py", "command.py", "shell.py",
                "subprocess.py", "system.py", "os.py",
                "exec", "command", "shell", "subprocess"
            ],
            "配置文件": [
                "config.py", "settings.py", "conf.py", "environment.py",
                "env.py", "secrets.py", "credentials.py",
                "config", "settings", ".env", "secrets"
            ],
        }

        try:
            for root, dirs, files in os.walk(self._project_root):
                # 检查目录名
                for dirname in dirs:
                    for area, patterns in risk_patterns.items():
                        if dirname.lower() in patterns:
                            rel_path = os.path.relpath(
                                os.path.join(root, dirname),
                                self._project_root
                            )
                            # 避免重复
                            if not any(ra["area"] == area and ra.get("directory") == rel_path
                                   for ra in risk_areas):
                                risk_areas.append({
                                    "area": area,
                                    "directory": rel_path,
                                    "files": []
                                })

                # 检查文件名
                for filename in files:
                    for area, patterns in risk_patterns.items():
                        if filename.lower() in patterns or any(
                            p in filename.lower() for p in patterns
                        ):
                            rel_path = os.path.relpath(
                                os.path.join(root, filename),
                                self._project_root
                            )
                            # 添加到对应区域
                            added = False
                            for ra in risk_areas:
                                if ra["area"] == area:
                                    if rel_path not in ra.get("files", []):
                                        ra.setdefault("files", []).append(rel_path)
                                    added = True
                                    break

                            if not added:
                                risk_areas.append({
                                    "area": area,
                                    "file": rel_path,
                                    "files": [rel_path]
                                })

                # 限制扫描深度
                if root.count(os.sep) > self._project_root.count(os.sep) + 3:
                    break

        except Exception as e:
            logger.warning(f"识别风险区域时出错: {e}")

        return risk_areas[:15]  # 最多返回15个

    def get_stats_summary(self) -> str:
        """
        获取统计摘要

        Returns:
            格式化的统计信息
        """
        lines = [
            f"## {self.name} 侦察结果摘要",
            "",
            f"**项目路径**: {self._project_root}",
            "",
        ]

        if self._tech_stack:
            lines.append("**技术栈**:")
            for category, value in self._tech_stack.items():
                if isinstance(value, list) and value:
                    lines.append(f"- {category}: {', '.join(value)}")
                else:
                    lines.append(f"- {category}: {value}")
            lines.append("")

        if self._entry_points:
            lines.append(f"**入口点** ({len(self._entry_points)} 个):")
            for ep in self._entry_points[:10]:
                if "file" in ep:
                    lines.append(f"- [{ep.get('type', 'unknown')}] {ep['file']}")
                elif "directory" in ep:
                    lines.append(f"- [{ep.get('type', 'unknown')}] {ep['directory']}/")
            lines.append("")

        if self._high_risk_areas:
            lines.append(f"**高风险区域** ({len(self._high_risk_areas)} 个):")
            for area in self._high_risk_areas[:10]:
                lines.append(f"- **{area['area']}**: {area.get('directory', area.get('file', 'N/A'))}")
            lines.append("")

        return "\n".join(lines)


__all__ = ["ReconAgent"]
