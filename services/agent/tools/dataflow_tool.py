"""
数据流分析工具

追踪变量从数据源（如用户输入）到数据汇（如危险函数）的路径
检测中间是否经过净化处理
"""
import asyncio
import json
import logging
import re
from typing import Any, Dict, List, Optional, Type
from pydantic import BaseModel, Field

from .base import AgentTool, ToolResult
from services.llm.service import LLMService

logger = logging.getLogger(__name__)


class DataFlowAnalysisInput(BaseModel):
    """数据流分析输入"""
    source_code: str = Field(description="包含数据源和完整代码路径的代码")
    variable_name: str = Field(description="要追踪的变量名")
    file_path: str = Field(default="unknown", description="文件路径")
    language: str = Field(default="php", description="编程语言")


class DataFlowAnalysisTool(AgentTool):
    """
    数据流分析工具

    追踪变量从源（如用户输入）到汇（如危险函数）的路径

    功能：
    1. 识别数据源类型（$_GET, $_POST, request.GET等）
    2. 检测净化方法（htmlspecialchars, addslashes等）
    3. 识别危险函数（mysql_query, eval, shell_exec等）
    4. 生成完整的数据流路径
    5. 计算风险等级
    """

    def __init__(self, llm_service: LLMService):
        super().__init__()
        self.llm_service = llm_service

    @property
    def name(self) -> str:
        return "dataflow_analysis"

    @property
    def description(self) -> str:
        return """分析代码中的数据流，追踪变量从源（如用户输入）到汇（如危险函数）的路径。

使用场景:
- 追踪用户输入如何流向危险函数
- 分析变量是否经过净化处理
- 识别污点传播路径

输入:
- source_code: 包含数据源和完整代码路径的代码片段
- variable_name: 要追踪的变量名
- file_path: 文件路径
- language: 编程语言（默认: php）

输出:
- 数据源类型（如 $_GET, $_POST, request.GET）
- 是否经过净化处理
- 使用的净化方法
- 流向的危险函数列表
- 完整的数据流路径（步骤、行号、描述、代码片段）
- 风险等级（high/medium/low/none）
- 详细解释

示例:
Action: dataflow_analysis
Action Input: {
    "source_code": "$id = $_GET['id']; $sql = \"SELECT * FROM users WHERE id = '$id'\"; mysql_query($sql);",
    "variable_name": "id",
    "file_path": "index.php",
    "language": "php"
}"""

    @property
    def args_schema(self) -> Type[BaseModel]:
        return DataFlowAnalysisInput

    async def _execute(
        self,
        source_code: str,
        variable_name: str,
        file_path: str = "unknown",
        language: str = "php",
        **kwargs
    ) -> ToolResult:
        """
        执行数据流分析

        首先尝试基于规则的快速分析，如需更详细分析可调用 LLM

        返回 ToolResult 格式，其中 metadata 包含完整的分析结果供 Agent 使用
        """
        import time
        start_time = time.time()

        try:
            # 首先使用基于规则的快速分析
            quick_analysis = self._quick_pattern_analysis(
                source_code, variable_name, file_path, language
            )

            # 如果规则分析找到了足够的信息，直接返回
            if quick_analysis.get("dataflow_path") and len(quick_analysis["dataflow_path"]) >= 2:
                result_text = self._format_analysis_result(
                    quick_analysis, variable_name, file_path, used_llm=False
                )
                duration_ms = int((time.time() - start_time) * 1000)
                return ToolResult(
                    success=True,
                    data=result_text,
                    duration_ms=duration_ms,
                    metadata={
                        "variable": variable_name,
                        "file_path": file_path,
                        "analysis": quick_analysis,
                        "dataflow_path": quick_analysis.get("dataflow_path", []),
                        "source_type": quick_analysis.get("source_type"),
                        "sanitized": quick_analysis.get("sanitized"),
                        "sanitization_methods": quick_analysis.get("sanitization_methods", []),
                        "dangerous_sinks": quick_analysis.get("dangerous_sinks", []),
                        "risk_level": quick_analysis.get("risk_level"),
                    }
                )

            # 规则分析信息不足，尝试 LLM 增强
            try:
                # 设置 2 分钟超时
                llm_analysis = await asyncio.wait_for(
                    self._llm_enhanced_analysis(
                        source_code, variable_name, file_path, language, quick_analysis
                    ),
                    timeout=120.0
                )
                result_text = self._format_analysis_result(
                    llm_analysis, variable_name, file_path, used_llm=True
                )
                duration_ms = int((time.time() - start_time) * 1000)
                return ToolResult(
                    success=True,
                    data=result_text,
                    duration_ms=duration_ms,
                    metadata={
                        "variable": variable_name,
                        "file_path": file_path,
                        "analysis": llm_analysis,
                        "dataflow_path": llm_analysis.get("dataflow_path", quick_analysis.get("dataflow_path", [])),
                        "source_type": llm_analysis.get("source_type", quick_analysis.get("source_type")),
                        "sanitized": llm_analysis.get("sanitized", quick_analysis.get("sanitized")),
                        "sanitization_methods": llm_analysis.get("sanitization_methods", quick_analysis.get("sanitization_methods", [])),
                        "dangerous_sinks": llm_analysis.get("dangerous_sinks", quick_analysis.get("dangerous_sinks", [])),
                        "risk_level": llm_analysis.get("risk_level", quick_analysis.get("risk_level")),
                    }
                )

            except asyncio.TimeoutError:
                logger.debug(f"数据流分析 LLM 调用超时，使用快速分析结果")
                result_text = self._format_analysis_result(
                    quick_analysis, variable_name, file_path,
                    used_llm=False, note="LLM调用超时，使用规则分析"
                )
                duration_ms = int((time.time() - start_time) * 1000)
                return ToolResult(
                    success=True,
                    data=result_text,
                    duration_ms=duration_ms,
                    metadata={
                        "variable": variable_name,
                        "file_path": file_path,
                        "analysis": quick_analysis,
                        "dataflow_path": quick_analysis.get("dataflow_path", []),
                        "source_type": quick_analysis.get("source_type"),
                        "sanitized": quick_analysis.get("sanitized"),
                        "sanitization_methods": quick_analysis.get("sanitization_methods", []),
                        "dangerous_sinks": quick_analysis.get("dangerous_sinks", []),
                        "risk_level": quick_analysis.get("risk_level"),
                    }
                )

        except Exception as e:
            logger.error(f"数据流分析失败: {e}")
            return ToolResult(
                success=False,
                error=f"数据流分析失败: {str(e)}"
            )

    def _quick_pattern_analysis(
        self,
        source_code: str,
        variable_name: str,
        file_path: str,
        language: str
    ) -> Dict[str, Any]:
        """
        基于规则的快速数据流分析（不依赖 LLM）

        返回:
        {
            "source_type": "user_input_get",
            "sanitized": False,
            "sanitization_methods": [],
            "dangerous_sinks": ["mysql_query"],
            "risk_level": "high",
            "dataflow_path": [...]
        }
        """
        result = {
            "source_type": "unknown",
            "sanitized": False,
            "sanitization_methods": [],
            "dangerous_sinks": [],
            "risk_level": "low",
            "dataflow_path": []
        }

        # 按行分割代码进行分析
        lines = source_code.split('\n')
        dataflow_path = []
        step = 1
        found_source = False
        found_sink = False
        sanitized = False

        # 数据源模式（根据语言）
        source_patterns = {
            "php": [
                (r'\$_GET\s*\[\s*["\']?(\w+)["\']?\s*\]', '$_GET'),
                (r'\$_POST\s*\[\s*["\']?(\w+)["\']?\s*\]', '$_POST'),
                (r'\$_REQUEST\s*\[\s*["\']?(\w+)["\']?\s*\]', '$_REQUEST'),
                (r'\$_COOKIE\s*\[\s*["\']?(\w+)["\']?\s*\]', '$_COOKIE'),
                (r'\$_SERVER\s*\[["\']?\s*[\'"]REQUEST_URI[\'"]?\s*\]', '$_SERVER'),
                (r'\$_FILES\s*\[\s*["\']?(\w+)["\']?\s*\]', '$_FILES'),
            ],
            "python": [
                (r'request\.GET\.get\s*\(\s*["\'](\w+)["\']', 'request.GET'),
                (r'request\.POST\.get\s*\(\s*["\'](\w+)["\']', 'request.POST'),
                (r'request\.COOKIES\.get\s*\(\s*["\'](\w+)["\']', 'request.COOKIES'),
                (r'request\.args\.get\s*\(\s*["\'](\w+)["\']', 'request.args'),  # Flask
                (r'request\.form\.get\s*\(\s*["\'](\w+)["\']', 'request.form'),  # Flask
                (r'request\.values\.get\s*\(\s*["\'](\w+)["\']', 'request.values'),  # Flask
                (r'request\.json\.get\s*\(\s*["\'](\w+)["\']', 'request.json'),  # Flask JSON
                (r'flask\.request\.args\.get\s*\(\s*["\'](\w+)["\']', 'flask.request.args'),
                (r'flask\.request\.form\.get\s*\(\s*["\'](\w+)["\']', 'flask.request.form'),
                (r'request\.data\.get\s*\(\s*["\'](\w+)["\']', 'request.data'),  # Django REST
                (r'self\.request\.query_params\.get\s*\(\s*["\'](\w+)["\']', 'query_params'),  # Django REST
            ],
            "javascript": [
                (r'request\.query\.(?:params|get|query)\s*\(\s*["\'](\w+)["\']', 'request.query'),
                (r'request\.body\.(?:params|get)', 'request.body'),
                (r'req\.query\.(?:params|get|query)', 'req.query'),
                (r'req\.body\.(?:params|get)', 'req.body'),
                (r'req\.params\.(\w+)', 'req.params'),
                (r'req\.query\.(\w+)', 'req.query'),
                (r'request\.params\.(\w+)', 'request.params'),
            ],
            "java": [
                (r'request\.getParameter\s*\(\s*["\'](\w+)["\']', 'request.getParameter'),
                (r'@RequestParam.*?["\'](\w+)["\']', '@RequestParam'),
                (r'@PathVariable.*?["\'](\w+)["\']', '@PathVariable'),
                (r'@RequestBody.*?(\w+)', '@RequestBody'),
            ],
            "go": [
                (r'c\.Query\.(?:Get|Query)\s*\(\s*["\'](\w+)["\']', 'c.Query'),
                (r'r\.FormValue\s*\(\s*["\'](\w+)["\']', 'r.FormValue'),
                (r'c\.Param\s*\(\s*["\'](\w+)["\']', 'c.Param'),
            ],
        }

        # 获取对应语言的数据源模式
        patterns = source_patterns.get(language, source_patterns["php"])

        # 净化方法模式（通用）
        sanitize_patterns = [
            # PHP 净化方法
            (r'htmlspecialchars\s*\(', 'htmlspecialchars'),
            (r'htmlentities\s*\(', 'htmlentities'),
            (r'mysqli_real_escape_string\s*\(', 'mysqli_real_escape_string'),
            (r'mysql_real_escape_string\s*\(', 'mysql_real_escape_string'),
            (r'pg_escape_string\s*\(', 'pg_escape_string'),
            (r'addslashes\s*\(', 'addslashes'),
            (r'strip_tags\s*\(', 'strip_tags'),
            (r'filter_var\s*\([^,]+,\s*FILTER_SANITIZE', 'filter_var'),
            (r'mysql_escape_string\s*\(', 'mysql_escape_string'),
            (r'preg_replace\s*\([^,]+,\s*["\'].*/["\']', 'preg_replace'),
            (r'escape\s*\(', 'escape'),
            (r'sanitize\s*\(', 'sanitize'),
            (r'validate\s*\(', 'validate'),
            (r'ctype_\w+\s*\(', 'ctype'),
            (r'intval\s*\(', 'intval'),
            (r'floatval\s*\(', 'floatval'),
            (r'strval\s*\(', 'strval'),
            # Python 净化方法
            (r'html\.escape\s*\(', 'html.escape'),
            (r'cgi\.escape\s*\(', 'cgi.escape'),
            (r'markdown\.escape\s*\(', 'markdown.escape'),
            (r're\.sub\s*\(', 're.sub'),
            (r'strip_tags\s*\(', 'strip_tags'),
            (r'bleach\.clean\s*\(', 'bleach.clean'),
            (r'bleach\.linkify\s*\(', 'bleach.linkify'),
            # Python 类型转换
            (r'int\s*\(', 'int()'),
            (r'float\s*\(', 'float()'),
            (r'str\s*\(', 'str()'),
            # Python 验证
            (r'isinstance\s*\(', 'isinstance'),
            (r'validate_email\s*\(', 'validate_email'),
            (r'validate_url\s*\(', 'validate_url'),
            # JavaScript 净化方法
            (r'DOMPurify\.sanitize\s*\(', 'DOMPurify.sanitize'),
            (r'sanitizeHtml\s*\(', 'sanitizeHtml'),
            (r'escape\s*\(', 'escape'),
            (r'encodeURIComponent\s*\(', 'encodeURIComponent'),
            (r'encodeURI\s*\(', 'encodeURI'),
            (r'He\.encode\s*\(', 'He.encode'),
            # Node.js 净化
            (r'validator\.escape\s*\(', 'validator.escape'),
            (r's\.escape\s*\(', 's.escape'),
            (r'xss\s*\(', 'xss'),
            # Java 净化方法
            (r'StringEscapeUtils\.escapeHtml\s*\(', 'StringEscapeUtils.escapeHtml'),
            (r'StringEscapeUtils\.escapeSql\s*\(', 'StringEscapeUtils.escapeSql'),
            (r'HtmlUtils\.htmlEscape\s*\(', 'HtmlUtils.htmlEscape'),
            # 框架自动转义
            (r'\{\{.*\}\}', 'Template auto-escape'),
            (r'\{\{', 'Template auto-escape'),
        ]

        # 危险函数模式（通用）
        sink_patterns = [
            # SQL 相关
            (r'mysql_query\s*\(', 'mysql_query', 'SQL注入'),
            (r'mysqli_query\s*\(', 'mysqli_query', 'SQL注入'),
            (r'mysql_db_query\s*\(', 'mysql_db_query', 'SQL注入'),
            (r'pg_query\s*\(', 'pg_query', 'SQL注入'),
            (r'\$pdo->query\s*\(', 'pdo->query', 'SQL注入'),
            (r'->query\s*\(', '->query', 'SQL注入'),
            (r'DB::query\s*\(', 'DB::query', 'Laravel SQL注入'),
            (r'DB::select\s*\(', 'DB::select', 'Laravel SQL注入'),
            (r'execute\s*\(', 'execute', 'SQL执行'),
            (r'exec\s*\(', 'exec', '命令执行'),
            (r'query\s*\(', 'query', '数据库查询'),
            (r'cursor\.execute\s*\(', 'cursor.execute', 'Python SQL注入'),
            (r'conn\.execute\s*\(', 'conn.execute', 'Python SQL注入'),
            (r'engine\.execute\s*\(', 'engine.execute', 'Python SQL注入'),
            # Python ORM (raw SQL)
            (r'raw\s*\(', 'raw', 'Django SQL注入'),
            (r'Extra\s*\(', 'Extra', 'Django SQL注入'),
            (r'execute_raw\s*\(', 'execute_raw', 'SQLAlchemy'),
            # 命令执行
            (r'shell_exec\s*\(', 'shell_exec', '命令注入'),
            (r'system\s*\(', 'system', '命令注入'),
            (r'passthru\s*\(', 'passthru', '命令注入'),
            (r'popen\s*\(', 'popen', '命令注入'),
            (r'proc_open\s*\(', 'proc_open', '命令注入'),
            (r'exec\s*\(', 'exec', '命令执行'),
            # Python 命令执行
            (r'os\.system\s*\(', 'os.system', 'Python 命令注入'),
            (r'subprocess\.call\s*\(', 'subprocess.call', 'Python 命令注入'),
            (r'subprocess\.Popen\s*\(', 'subprocess.Popen', 'Python 命令注入'),
            (r'subprocess\.run\s*\(', 'subprocess.run', 'Python 命令注入'),
            # Node.js 命令执行
            (r'child_process\.exec\s*\(', 'child_process.exec', 'Node.js 命令注入'),
            (r'spawn\s*\(', 'spawn', 'Node.js 命令注入'),
            (r'execSync\s*\(', 'execSync', 'Node.js 命令注入'),
            # 代码执行
            (r'eval\s*\(', 'eval', '代码执行'),
            (r'assert\s*\(', 'assert', '代码执行'),
            (r'create_function\s*\(', 'create_function', '代码创建'),
            # Python 代码执行
            (r'__import__\s*\(', '__import__', 'Python 代码执行'),
            (r'getattr\s*\(', 'getattr', 'Python 代码执行'),
            # Node.js 代码执行
            (r'eval\s*\(', 'eval', 'Node.js 代码执行'),
            (r'Function\s*\(', 'Function', 'Node.js 代码执行'),
            # 文件操作
            (r'file_get_contents\s*\(', 'file_get_contents', '文件包含'),
            (r'file\s*\([^,]+,\s*["\']?\s*\$', 'file() 伪协议', '文件包含'),
            (r'fopen\s*\([^,]+,\s*["\']?\s*\$', 'fopen', '文件写入'),
            (r'fwrite\s*\(', 'fwrite', '文件写入'),
            (r'include\s*\(', 'include', '文件包含'),
            (r'require\s*\(', 'require', '文件包含'),
            (r'include_once\s*\(', 'include_once', '文件包含'),
            (r'require_once\s*\(', 'require_once', '文件包含'),
            # Python 文件操作
            (r'open\s*\([^,]+,\s*[\'"]?[rw]', 'open', 'Python 文件操作'),
            (r'Path\.open\s*\(', 'Path.open', 'Python 文件操作'),
            # Node.js 文件操作
            (r'fs\.readFile\s*\(', 'fs.readFile', 'Node.js 文件读取'),
            (r'fs\.writeFile\s*\(', 'fs.writeFile', 'Node.js 文件写入'),
            # 模板注入
            (r'template\.render\s*\(', 'template.render', '模板注入'),
            (r'render_template\s*\(', 'render_template', '模板注入'),
            # Python 模板注入
            (r'Jinja2\.Template\s*\(', 'Jinja2.Template', 'Python 模板注入'),
            (r'mako\.Template\s*\(', 'mako.Template', 'Python 模板注入'),
            # XSS
            (r'echo\s+', 'echo', 'XSS'),
            (r'print\s*\(', 'print', 'XSS'),
            (r'innerHTML\s*=', 'innerHTML', 'DOM XSS'),
            (r'outerHTML\s*=', 'outerHTML', 'DOM XSS'),
            (r'document\.write\s*\(', 'document.write', 'XSS'),
            (r'response\.write\s*\(', 'response.write', 'XSS'),
            (r'res\.send\s*\(', 'res.send', 'XSS'),
            # SSRF
            (r'curl_init\s*\(', 'curl_init', 'SSRF'),
            (r'file_get_contents\s*\([\'"]http', 'file_get_contents', 'SSRF'),
            (r'fopen\s*\([\'"]http', 'fopen', 'SSRF'),
            (r'fetch\s*\(', 'fetch', 'SSRF'),
            (r'axios\.get\s*\(', 'axios.get', 'SSRF'),
            (r'requests\.get\s*\(', 'requests.get', 'Python SSRF'),
            (r'urllib\.request\.urlopen\s*\(', 'urlopen', 'Python SSRF'),
        ]

        # 逐行分析代码
        for i, line in enumerate(lines, start=1):
            line_stripped = line.strip()

            # 检查是否包含变量名
            if variable_name not in line_stripped:
                continue

            # 检查是否是数据源
            if not found_source:
                for pattern, source_name in patterns:
                    match = re.search(pattern, line, re.IGNORECASE)
                    if match:
                        captured_var = match.group(1) if match.lastindex else variable_name
                        if captured_var.lower() == variable_name.lower() or match.lastindex == 0:
                            result["source_type"] = source_name
                            dataflow_path.append({
                                "step": step,
                                "line": i,
                                "description": f"用户通过 {source_name} 获取输入，变量名: ${variable_name}",
                                "code_snippet": line_stripped,
                                "type": "source"
                            })
                            found_source = True
                            step += 1
                            break

            # 检查净化方法
            for pattern, method_name in sanitize_patterns:
                if re.search(pattern, line, re.IGNORECASE):
                    if not sanitized:
                        result["sanitized"] = True
                        sanitized = True
                        if method_name not in result["sanitization_methods"]:
                            result["sanitization_methods"].append(method_name)
                        dataflow_path.append({
                            "step": step,
                            "line": i,
                            "description": f"变量经过净化处理: {method_name}",
                            "code_snippet": line_stripped,
                            "type": "sanitizer"
                        })
                        step += 1
                        break

            # 检查危险函数
            for pattern, sink_name, vuln_type in sink_patterns:
                if re.search(pattern, line, re.IGNORECASE):
                    if sink_name not in result["dangerous_sinks"]:
                        result["dangerous_sinks"].append(sink_name)
                    dataflow_path.append({
                        "step": step,
                        "line": i,
                        "description": f"变量流向危险函数: {sink_name} ({vuln_type})",
                        "code_snippet": line_stripped,
                        "type": "sink",
                        "vulnerability_type": vuln_type
                    })
                    found_sink = True
                    step += 1

        # 计算风险等级
        if found_source and found_sink:
            if not sanitized:
                result["risk_level"] = "high"
            else:
                result["risk_level"] = "medium"
        elif found_sink:
            result["risk_level"] = "medium"
        elif found_source:
            result["risk_level"] = "low"

        result["dataflow_path"] = dataflow_path

        return result

    async def _llm_enhanced_analysis(
        self,
        source_code: str,
        variable_name: str,
        file_path: str,
        language: str,
        quick_analysis: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        使用 LLM 进行增强分析

        在规则分析的基础上，提供更详细的数据流解释
        """
        analysis_prompt = f"""分析以下代码中变量 '{variable_name}' 的数据流。

文件: {file_path}
语言: {language}

代码:
```
{source_code}
```

请分析:
1. 变量 '{variable_name}' 的来源是什么？（用户输入、配置、数据库等）
2. 变量在传递过程中是否经过了净化/验证？
3. 变量最终流向了哪些危险函数？
4. 完整的数据流路径是什么（按步骤描述）？

请返回 JSON 格式的分析结果，包含以下字段:
```json
{{
    "source_type": "数据源类型（如: user_input_get, user_input_post, config, database）",
    "sanitized": true/false,
    "sanitization_methods": ["净化方法1", "净化方法2"],
    "dangerous_sinks": ["危险函数1", "危险函数2"],
    "risk_level": "high/medium/low/none",
    "dataflow_path": [
        {{
            "step": 1,
            "line": 10,
            "description": "步骤描述",
            "code_snippet": "代码片段"
        }}
    ],
    "explanation": "详细的数据流分析解释"
}}
```

注意：
- step: 步骤编号（从1开始）
- line: 行号（从1开始）
- description: 清晰描述这一步发生了什么
- code_snippet: 相关的代码片段
"""

        try:
            # 使用 LLM 分析代码
            response_text = await self.llm_service.ask_ai(
                messages=[{"role": "user", "content": analysis_prompt}],
                temperature=0.3
            )

            # 尝试解析 JSON
            if "```json" in response_text:
                # 提取 JSON 代码块
                json_start = response_text.find("```json") + 7
                json_end = response_text.find("```", json_start)
                json_str = response_text[json_start:json_end].strip()
            elif "```" in response_text:
                # 提取通用代码块
                json_start = response_text.find("```") + 3
                json_end = response_text.find("```", json_start)
                json_str = response_text[json_start:json_end].strip()
            else:
                # 直接尝试解析整个响应
                json_str = response_text.strip()

            # 去除可能的 markdown 标记
            json_str = json_str.strip()
            if json_str.startswith('json'):
                json_str = json_str[4:].strip()

            analysis = json.loads(json_str)

            # 合并规则分析的基础信息
            if not analysis.get("source_type") or analysis.get("source_type") == "unknown":
                analysis["source_type"] = quick_analysis.get("source_type", "unknown")

            if not analysis.get("sanitized") and quick_analysis.get("sanitized"):
                analysis["sanitized"] = True

            if not analysis.get("sanitization_methods") and quick_analysis.get("sanitization_methods"):
                analysis["sanitization_methods"] = quick_analysis["sanitization_methods"]

            if not analysis.get("dangerous_sinks") and quick_analysis.get("dangerous_sinks"):
                analysis["dangerous_sinks"] = quick_analysis["dangerous_sinks"]

            return analysis

        except json.JSONDecodeError as e:
            logger.debug(f"LLM 返回的不是有效 JSON: {e}")
            return quick_analysis
        except Exception as e:
            logger.error(f"LLM 分析失败: {e}")
            return quick_analysis

    def _format_analysis_result(
        self,
        analysis: Dict[str, Any],
        variable_name: str,
        file_path: str,
        used_llm: bool = False,
        note: str = ""
    ) -> str:
        """格式化分析结果为可读的字符串（简洁版）"""
        lines = []

        # 标题行（简洁）
        source_type = analysis.get("source_type", "unknown")
        source_display = {
            "user_input_get": "$_GET",
            "user_input_post": "$_POST",
            "user_input_request": "$_REQUEST",
            "user_input_cookie": "$_COOKIE",
        }.get(source_type, source_type)

        dangerous_sinks = analysis.get("dangerous_sinks", [])
        risk_level = analysis.get("risk_level", "low")

        # 简洁的单行摘要
        parts = [f"变量: {variable_name}"]
        parts.append(f"来源: {source_display}")

        sanitized = analysis.get("sanitized", False)
        if sanitized:
            methods = analysis.get("sanitization_methods", [])
            if methods:
                parts.append(f"净化: {', '.join(methods)}")

        if dangerous_sinks:
            parts.append(f"危险函数: {', '.join(dangerous_sinks)}")

        parts.append(f"风险: {risk_level.upper()}")

        lines.append(" | ".join(parts))

        # 数据流路径（简化显示）
        dataflow_path = analysis.get("dataflow_path", [])
        if dataflow_path:
            lines.append("数据流:")
            for step_data in dataflow_path[:3]:  # 最多显示3步
                step_line = step_data.get("line", "?")
                step_desc = step_data.get("description", "")
                lines.append(f"  L{step_line}: {step_desc}")
            if len(dataflow_path) > 3:
                lines.append(f"  ... (+{len(dataflow_path) - 3} 步)")

        return "\n".join(lines)


__all__ = ["DataFlowAnalysisTool"]
