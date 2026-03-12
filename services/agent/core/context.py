"""
上下文管理模块

提供对话上下文的管理和裁剪功能，控制 token 使用量
"""
import logging
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class Message:
    """对话消息"""
    role: str
    content: str
    tokens: int = 0
    timestamp: float = 0.0

    def to_dict(self) -> Dict[str, str]:
        """转换为字典"""
        return {"role": self.role, "content": self.content}


@dataclass
class ContextWindow:
    """上下文窗口配置"""
    max_tokens: int = 8000
    system_prompt_tokens: int = 1000
    reserved_tokens: int = 500
    history_ratio: float = 0.6  # 历史消息占可用 token 的比例

    @property
    def available_tokens(self) -> int:
        """可用于对话的 token 数"""
        return self.max_tokens - self.system_prompt_tokens - self.reserved_tokens

    @property
    def max_history_tokens(self) -> int:
        """历史消息最大 token 数"""
        return int(self.available_tokens * self.history_ratio)


class TokenCounter:
    """Token 计数器（基于字符数的估算）"""

    # 不同语言的 token/字符 比率估算
    TOKEN_RATIOS = {
        "python": 0.25,     # 约 4 字符 = 1 token
        "javascript": 0.25,
        "html": 0.3,
        "json": 0.2,
        "text": 0.3,        # 默认
    }

    @staticmethod
    def estimate_tokens(text: str, language: str = "text") -> int:
        """
        估算文本的 token 数量

        Args:
            text: 要估算的文本
            language: 语言类型

        Returns:
            估算的 token 数量
        """
        if not text:
            return 0

        # 获取语言的 token 比率
        ratio = TokenCounter.TOKEN_RATIOS.get(language, 0.3)

        # 基础估算
        char_count = len(text)
        token_count = int(char_count * ratio)

        # 考虑空行和缩进
        line_count = text.count('\n') + 1
        token_count += line_count // 10  # 每 10 行增加约 1 token

        return max(1, token_count)

    @staticmethod
    def estimate_message_tokens(message: Dict[str, str], language: str = "text") -> int:
        """
        估算消息的 token 数量

        Args:
            message: 消息字典，包含 role 和 content
            language: 内容的语言类型

        Returns:
            估算的 token 数量
        """
        content = message.get("content", "")
        return TokenCounter.estimate_tokens(content, language)


class ContextManager:
    """
    上下文管理器

    负责管理对话历史，裁剪上下文以控制 token 使用量
    """

    def __init__(
        self,
        max_tokens: int = 8000,
        system_prompt: str = "",
        max_history_messages: int = 20,
    ):
        """
        初始化上下文管理器

        Args:
            max_tokens: 最大 token 数
            system_prompt: 系统提示词
            max_history_messages: 最大历史消息数量
        """
        self.window = ContextWindow(max_tokens=max_tokens)
        self.system_prompt = system_prompt

        # 更新系统提示词 token 估算
        if system_prompt:
            self.window.system_prompt_tokens = TokenCounter.estimate_tokens(
                system_prompt, "text"
            )

        self.max_history_messages = max_history_messages

        # 消息历史
        self.messages: List[Message] = []

        # 统计信息
        self.total_tokens_used: int = 0
        self.trimmed_count: int = 0

    def add_message(self, role: str, content: str, language: str = "text") -> None:
        """
        添加消息到历史

        Args:
            role: 消息角色（user/assistant/system）
            content: 消息内容
            language: 内容语言类型
        """
        import time

        tokens = TokenCounter.estimate_tokens(content, language)

        message = Message(
            role=role,
            content=content,
            tokens=tokens,
            timestamp=time.time()
        )

        self.messages.append(message)
        self.total_tokens_used += tokens

        logger.debug(
            f"Added message: {role}, {tokens} tokens, "
            f"total messages: {len(self.messages)}"
        )

    def get_current_tokens(self) -> int:
        """
        获取当前上下文的总 token 数

        Returns:
            当前 token 总数
        """
        total = self.window.system_prompt_tokens
        for msg in self.messages:
            total += msg.tokens
        return total

    def trim_context(
        self,
        preserve_system: bool = True,
        preserve_last_n: int = 4,
    ) -> List[Message]:
        """
        裁剪上下文以适应 token 限制

        Args:
            preserve_system: 是否保留系统消息
            preserve_last_n: 保留最后 N 条消息

        Returns:
            裁剪后的消息列表
        """
        if not self.messages:
            return []

        current_tokens = self.get_current_tokens()
        max_allowed = self.window.max_tokens - self.window.reserved_tokens

        if current_tokens <= max_allowed:
            return self.messages.copy()

        logger.info(
            f"Context too large ({current_tokens} > {max_allowed} tokens), "
            f"trimming..."
        )

        # 策略：保留最近的 N 条消息
        trimmed = self.messages[-preserve_last_n:]

        # 检查是否仍然过大
        trimmed_tokens = sum(msg.tokens for msg in trimmed)
        while trimmed_tokens > self.window.max_history_tokens and len(trimmed) > 2:
            # 移除最旧的消息（除最后2条外）
            removed = trimmed.pop(0)
            trimmed_tokens -= removed.tokens
            self.trimmed_count += 1

        logger.info(
            f"Trimmed context: {len(self.messages)} -> {len(trimmed)} messages, "
            f"{current_tokens} -> ~{trimmed_tokens + self.window.system_prompt_tokens} tokens"
        )

        return trimmed

    def build_messages(
        self,
        include_system: bool = True,
        trim: bool = True,
    ) -> List[Dict[str, str]]:
        """
        构建发送给 LLM 的消息列表

        Args:
            include_system: 是否包含系统提示词
            trim: 是否裁剪上下文

        Returns:
            消息字典列表
        """
        messages = []

        # 添加系统消息
        if include_system and self.system_prompt:
            messages.append({
                "role": "system",
                "content": self.system_prompt
            })

        # 获取历史消息
        if trim:
            history = self.trim_context()
        else:
            history = self.messages

        # 添加历史消息
        for msg in history:
            messages.append(msg.to_dict())

        return messages

    def get_summary(self) -> Dict[str, Any]:
        """
        获取上下文摘要信息

        Returns:
            摘要字典
        """
        history_tokens = sum(msg.tokens for msg in self.messages)

        return {
            "total_messages": len(self.messages),
            "history_tokens": history_tokens,
            "system_prompt_tokens": self.window.system_prompt_tokens,
            "total_tokens": history_tokens + self.window.system_prompt_tokens,
            "max_tokens": self.window.max_tokens,
            "utilization": (
                (history_tokens + self.window.system_prompt_tokens) / self.window.max_tokens
                if self.window.max_tokens > 0 else 0
            ),
            "trimmed_count": self.trimmed_count,
            "total_tokens_used": self.total_tokens_used,
        }

    def clear(self, preserve_system: bool = False) -> None:
        """
        清空消息历史

        Args:
            preserve_system: 是否保留系统提示词
        """
        self.messages.clear()
        if not preserve_system:
            self.system_prompt = ""
            self.window.system_prompt_tokens = 0

    def get_recent_context(self, n: int = 5) -> str:
        """
        获取最近的对话上下文摘要

        Args:
            n: 获取最近 N 条消息

        Returns:
            上下文摘要字符串
        """
        recent = self.messages[-n:]
        if not recent:
            return "（无对话历史）"

        lines = ["## 最近对话摘要\n"]
        for msg in recent:
            role_icon = {"user": "👤", "assistant": "🤖", "system": "⚙️"}.get(msg.role, "💬")
            content_preview = msg.content[:100]
            if len(msg.content) > 100:
                content_preview += "..."
            lines.append(f"{role_icon} {msg.role}: {content_preview}")

        return "\n".join(lines)


class ContextWindowBuilder:
    """
    上下文窗口构建器

    帮助快速构建和管理上下文窗口
    """

    @staticmethod
    def create(
        max_tokens: int = 8000,
        system_prompt: str = "",
        **kwargs
    ) -> ContextManager:
        """
        创建上下文管理器

        Args:
            max_tokens: 最大 token 数
            system_prompt: 系统提示词
            **kwargs: 其他参数

        Returns:
            ContextManager 实例
        """
        return ContextManager(
            max_tokens=max_tokens,
            system_prompt=system_prompt,
            **kwargs
        )

    @staticmethod
    def from_messages(
        messages: List[Dict[str, str]],
        max_tokens: int = 8000,
        system_prompt: str = "",
    ) -> ContextManager:
        """
        从消息列表创建上下文管理器

        Args:
            messages: 消息列表
            max_tokens: 最大 token 数
            system_prompt: 系统提示词

        Returns:
            ContextManager 实例
        """
        manager = ContextManager(
            max_tokens=max_tokens,
            system_prompt=system_prompt
        )

        for msg in messages:
            manager.add_message(
                role=msg.get("role", "user"),
                content=msg.get("content", "")
            )

        return manager


__all__ = [
    "Message",
    "ContextWindow",
    "TokenCounter",
    "ContextManager",
    "ContextWindowBuilder",
]
