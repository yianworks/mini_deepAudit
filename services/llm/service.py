"""
LLM 服务层 - 封装 LiteLLM 通信

提供统一的 ask_ai() 接口，屏蔽不同 LLM 提供商的差异
"""
import logging
from typing import List, Dict, Any, Optional
from litellm import completion
from config import get_settings

logger = logging.getLogger(__name__)


class LLMService:
    """LLM 服务类"""

    def __init__(self):
        """初始化 LLM 服务"""
        # 配置 LiteLLM 日志级别（减少冗余日志）
        self._configure_litellm_logging()

        self.settings = get_settings()
        self.model = self.settings.model
        self.api_key = self.settings.api_key
        self.api_base = self.settings.api_base

        logger.info(f"LLM Service initialized with model: {self.model}")

    def _configure_litellm_logging(self):
        """配置 LiteLLM 的日志级别"""
        import litellm
        import logging

        # 设置 LiteLLM 为 WARNING 级别（减少 DEBUG 和 INFO 日志）
        litellm.set_verbose = False  # 禁用详细输出

        # 配置 LiteLLM 相关的日志记录器
        litellm_loggers = [
            'litellm',
            'LiteLLM',
            'litellm.litellm_logging',
            'litellm.cost_calculator',
            'litellm.utils',
            'httpx',
            'httpcore',
        ]
        for logger_name in litellm_loggers:
            llm_logger = logging.getLogger(logger_name)
            llm_logger.setLevel(logging.WARNING)

    def ask_ai(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> str:
        """
        发送对话给 LLM，返回响应文本

        Args:
            messages: 对话消息列表
                [{"role": "system", "content": "..."},
                 {"role": "user", "content": "..."}]
            temperature: 温度参数（覆盖配置）
            max_tokens: 最大 token 数（覆盖配置）

        Returns:
            LLM 的响应文本
        """
        try:
            # 使用配置值，除非提供了覆盖参数
            temp = temperature if temperature is not None else self.settings.temperature
            max_tok = max_tokens if max_tokens is not None else self.settings.max_tokens

            # 构建请求参数
            kwargs = {
                "model": self.model,
                "messages": messages,
                "temperature": temp,
                "max_tokens": max_tok,
            }

            # 添加可选参数
            if self.api_key:
                kwargs["api_key"] = self.api_key
            if self.api_base:
                kwargs["api_base"] = self.api_base

            logger.debug(f"Calling LLM with {len(messages)} messages")

            # 调用 LLM
            response = completion(**kwargs)

            # 提取响应文本
            content = response["choices"][0]["message"]["content"]

            logger.debug(f"LLM response length: {len(content)} characters")

            return content

        except Exception as e:
            logger.error(f"LLM call failed: {e}")
            raise LLMError(f"LLM 调用失败: {e}")


class LLMError(Exception):
    """LLM 服务异常"""
    pass
