"""
JSON 解析器

用于从 LLM 输出中提取结构化数据
支持多种格式的 Action/Action Input 和 Final Answer 解析
"""
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


@dataclass
class ParsedAction:
    """
    解析后的动作

    Attributes:
        action: 动作名称
        action_input: 动作输入参数
        raw_text: 原始文本
        confidence: 解析置信度 (0-1)
    """
    action: str
    action_input: Dict[str, Any]
    raw_text: str = ""
    confidence: float = 1.0

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "action": self.action,
            "action_input": self.action_input,
            "raw_text": self.raw_text,
            "confidence": self.confidence,
        }


@dataclass
class ParsedAnswer:
    """
    解析后的最终答案

    Attributes:
        answer: 最终答案内容
        raw_text: 原始文本
        confidence: 解析置信度 (0-1)
    """
    answer: str
    raw_text: str = ""
    confidence: float = 1.0

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "answer": self.answer,
            "raw_text": self.raw_text,
            "confidence": self.confidence,
        }


@dataclass
class ParseResult:
    """
    LLM 响应解析结果

    Attributes:
        action: 解析出的动作（如果有）
        final_answer: 解析出的最终答案（如果有）
        thought: 思考过程（如果有）
        raw_response: 原始 LLM 响应
        parse_method: 使用的解析方法
        confidence: 整体解析置信度
    """
    action: Optional[ParsedAction] = None
    final_answer: Optional[ParsedAnswer] = None
    thought: Optional[str] = None
    raw_response: str = ""
    parse_method: str = "unknown"
    confidence: float = 0.0

    @property
    def has_action(self) -> bool:
        """是否包含动作"""
        return self.action is not None

    @property
    def has_final_answer(self) -> bool:
        """是否包含最终答案"""
        return self.final_answer is not None

    @property
    def is_valid(self) -> bool:
        """解析结果是否有效（至少有 action 或 final_answer）"""
        return self.has_action or self.has_final_answer

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "action": self.action.to_dict() if self.action else None,
            "final_answer": self.final_answer.to_dict() if self.final_answer else None,
            "thought": self.thought,
            "raw_response": self.raw_response,
            "parse_method": self.parse_method,
            "confidence": self.confidence,
            "has_action": self.has_action,
            "has_final_answer": self.has_final_answer,
            "is_valid": self.is_valid,
        }


class ReActParser:
    """
    ReAct 格式解析器

    解析标准的 ReAct 格式：
    Thought: ...
    Action: ...
    Action Input: ...
    Observation: ...
    Final Answer: ...
    """

    # 正则表达式模式
    THOUGHT_PATTERN = re.compile(r"Thought:\s*(.+?)(?:\n\s*(?:Action|Final Answer)|$)", re.IGNORECASE | re.DOTALL)
    ACTION_PATTERN = re.compile(r"Action:\s*(\w+)", re.IGNORECASE)
    ACTION_INPUT_PATTERN = re.compile(r"Action Input:\s*(.+?)(?:\n\s*(?:Thought|Action|Final Answer)|\Z)", re.IGNORECASE | re.DOTALL)
    # 使用贪婪匹配捕获多行 JSON，但限制在行尾或下一个 Thought/Action 之前
    FINAL_ANSWER_PATTERN = re.compile(r"Final Answer:\s*(.+)(?:\Z)", re.IGNORECASE | re.DOTALL)

    def parse(self, response: str) -> ParseResult:
        """
        解析 LLM 响应

        Args:
            response: LLM 响应文本

        Returns:
            ParseResult 对象
        """
        result = ParseResult(raw_response=response.strip())

        # 只在调试时输出详细信息
        logger.debug(f"[ReActParser] 响应长度: {len(response)}")

        # 提取思考过程
        thought_match = self.THOUGHT_PATTERN.search(response)
        if thought_match:
            result.thought = thought_match.group(1).strip()

        # 优先检查 Final Answer
        final_match = self.FINAL_ANSWER_PATTERN.search(response)
        if final_match:
            answer = final_match.group(1).strip()
            logger.debug(f"[ReActParser] Final Answer 长度: {len(answer)}")
            result.final_answer = ParsedAnswer(
                answer=answer,
                raw_text=final_match.group(0),
                confidence=0.9
            )
            result.parse_method = "react_final_answer"
            result.confidence = 0.9
            return result

        # 检查 Action
        action_match = self.ACTION_PATTERN.search(response)
        if action_match:
            action_name = action_match.group(1).strip()
            logger.debug(f"[ReActParser] Action: {action_name}")
            action_input = {}

            # 尝试提取 Action Input
            input_match = self.ACTION_INPUT_PATTERN.search(response)
            if input_match:
                input_str = input_match.group(1).strip()
                action_input = self._parse_action_input(input_str)

            result.action = ParsedAction(
                action=action_name,
                action_input=action_input,
                raw_text=action_match.group(0),
                confidence=0.8
            )
            result.parse_method = "react_action"
            result.confidence = 0.8
            return result

        # 无法解析
        logger.debug(f"[ReActParser] 无法解析响应")
        result.parse_method = "react_no_match"
        result.confidence = 0.0
        return result

    def _parse_action_input(self, input_str: str) -> Dict[str, Any]:
        """
        解析动作输入

        尝试多种格式：
        1. JSON 格式
        2. 纯字符串 -> {"query": input_str}
        3. 键值对格式

        Args:
            input_str: 输入字符串

        Returns:
            解析后的字典
        """
        # 尝试 JSON 格式
        try:
            return json.loads(input_str)
        except json.JSONDecodeError:
            pass

        # 尝试键值对格式 (如: key=value, key2=value2)
        if "=" in input_str and not input_str.startswith("{"):
            result = {}
            for pair in input_str.split(","):
                if "=" in pair:
                    key, value = pair.split("=", 1)
                    result[key.strip()] = value.strip()
            if result:
                return result

        # 纯字符串
        return {"query": input_str}


class JSONParser:
    """
    JSON 格式解析器

    解析纯 JSON 格式的 LLM 响应
    """

    def parse(self, response: str) -> ParseResult:
        """
        解析 LLM 响应

        Args:
            response: LLM 响应文本

        Returns:
            ParseResult 对象
        """
        result = ParseResult(raw_response=response.strip())
        result.parse_method = "json"

        logger.debug(f"[JSONParser] 响应长度: {len(response)}")

        # 清理响应
        cleaned = self._clean_json(response)

        # 尝试解析 JSON
        try:
            data = json.loads(cleaned)
            logger.debug(f"[JSONParser] 解析成功，键: {list(data.keys())}")

            # 检查是否有 final_answer 字段
            if "final_answer" in data:
                result.final_answer = ParsedAnswer(
                    answer=str(data["final_answer"]),
                    raw_text=cleaned,
                    confidence=0.95
                )
                result.confidence = 0.95
                return result

            # 检查是否有 action 字段
            if "action" in data:
                result.action = ParsedAction(
                    action=str(data["action"]),
                    action_input=data.get("action_input", {}),
                    raw_text=cleaned,
                    confidence=0.9
                )
                result.confidence = 0.9
                logger.debug(f"[JSONParser] action: {data['action']}")
                return result

            logger.debug(f"[JSONParser] 无 final_answer 或 action 字段")
            result.confidence = 0.0
            return result

        except json.JSONDecodeError as e:
            logger.debug(f"[JSONParser] 解析失败: {str(e)[:50]}")
            result.confidence = 0.0
            return result

    def _clean_json(self, response: str) -> str:
        """
        清理 JSON 字符串

        移除 markdown 代码块标记等

        Args:
            response: 原始响应

        Returns:
            清理后的字符串
        """
        # 移除 markdown 代码块
        response = re.sub(r'```json\s*', '', response)
        response = re.sub(r'```\s*$', '', response)

        # 移除注释
        response = re.sub(r'//.*?\n', '\n', response)
        response = re.sub(r'/\*.*?\*/', '', response, flags=re.DOTALL)

        return response.strip()


class CodeBlockParser:
    """
    代码块解析器

    解析包含在代码块中的 JSON 或其他结构化数据
    """

    def parse(self, response: str) -> ParseResult:
        """
        解析 LLM 响应

        Args:
            response: LLM 响应文本

        Returns:
            ParseResult 对象
        """
        result = ParseResult(raw_response=response.strip())
        result.parse_method = "code_block"

        logger.debug(f"[CodeBlockParser] 响应长度: {len(response)}")

        # 查找代码块
        code_blocks = re.findall(r'```(?:json)?\s*(.+?)```', response, re.DOTALL)

        for i, block in enumerate(code_blocks):
            # 尝试解析为 JSON
            try:
                data = json.loads(block.strip())
                logger.debug(f"[CodeBlockParser] 代码块 {i+1} 解析成功")

                if "final_answer" in data:
                    result.final_answer = ParsedAnswer(
                        answer=str(data["final_answer"]),
                        raw_text=block,
                        confidence=0.9
                    )
                    result.confidence = 0.9
                    return result

                if "action" in data:
                    result.action = ParsedAction(
                        action=str(data["action"]),
                        action_input=data.get("action_input", {}),
                        raw_text=block,
                        confidence=0.85
                    )
                    result.confidence = 0.85
                    logger.debug(f"[CodeBlockParser] action: {data['action']}")
                    return result

            except json.JSONDecodeError:
                continue

        logger.debug(f"[CodeBlockParser] 无法解析任何代码块")
        result.confidence = 0.0
        return result


class HybridParser:
    """
    混合解析器

    依次尝试多种解析方法，直到成功
    """

    def __init__(self):
        """初始化混合解析器"""
        self.parsers = [
            ("json", JSONParser()),
            ("code_block", CodeBlockParser()),
            ("react", ReActParser()),
        ]

    def parse(self, response: str) -> ParseResult:
        """
        解析 LLM 响应

        依次尝试各种解析方法，返回第一个有效结果

        Args:
            response: LLM 响应文本

        Returns:
            ParseResult 对象
        """
        logger.debug(f"[HybridParser] 响应长度: {len(response)}")

        for method_name, parser in self.parsers:
            try:
                logger.debug(f"[HybridParser] 尝试 {method_name}")
                result = parser.parse(response)
                result.parse_method = f"hybrid_{method_name}"

                if result.is_valid:
                    logger.debug(f"[HybridParser] 使用: {method_name}")
                    return result

            except Exception as e:
                logger.debug(f"[HybridParser] {method_name} 失败")
                continue

        # 所有方法都失败
        logger.debug(f"[HybridParser] 所有解析器都失败")
        result = ParseResult(raw_response=response.strip())
        result.parse_method = "hybrid_failed"
        result.confidence = 0.0
        return result

    def parse_with_fallback(
        self,
        response: str,
        available_tools: List[str]
    ) -> ParseResult:
        """
        带回退机制的解析

        如果无法解析，尝试从文本中提取工具名称

        Args:
            response: LLM 响应文本
            available_tools: 可用工具列表

        Returns:
            ParseResult 对象
        """
        # 先尝试正常解析
        result = self.parse(response)

        if result.is_valid:
            return result

        # 回退：尝试从文本中提取工具名称
        for tool_name in available_tools:
            # 查找工具名称（不区分大小写）
            pattern = re.compile(rf'\b({re.escape(tool_name)})\b', re.IGNORECASE)
            if pattern.search(response):
                # 找到工具名称，创建简单的 action
                result.action = ParsedAction(
                    action=tool_name,
                    action_input={"query": response[:500]},  # 使用部分文本作为查询
                    raw_text=response,
                    confidence=0.5
                )
                result.parse_method = "hybrid_fallback"
                result.confidence = 0.5
                return result

        return result


# 全局解析器实例
hybrid_parser = HybridParser()


def parse_llm_response(response: str) -> ParseResult:
    """
    解析 LLM 响应（便捷函数）

    Args:
        response: LLM 响应文本

    Returns:
        ParseResult 对象
    """
    return hybrid_parser.parse(response)


def parse_llm_response_with_fallback(
    response: str,
    available_tools: List[str]
) -> ParseResult:
    """
    解析 LLM 响应带回退（便捷函数）

    Args:
        response: LLM 响应文本
        available_tools: 可用工具列表

    Returns:
        ParseResult 对象
    """
    return hybrid_parser.parse_with_fallback(response, available_tools)
