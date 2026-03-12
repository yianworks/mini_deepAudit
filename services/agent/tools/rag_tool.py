"""
RAG 检索工具 - 语义搜索代码

使用向量检索引擎查找相关代码片段
"""
import asyncio
import logging
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from .base import AgentTool, ToolResult
from ...rag.retriever import CodeRetriever, RetrievalResult

logger = logging.getLogger(__name__)


# ============================================================================
# 输入 Schema
# ============================================================================

class RagQueryInput(BaseModel):
    """RAG 查询输入参数"""
    query: str = Field(
        description="查询文本，使用自然语言描述要查找的代码"
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=20,
        description="返回结果数量（1-20）"
    )
    filter_language: Optional[str] = Field(
        default=None,
        description="可选，过滤编程语言（如 python, javascript）"
    )
    min_score: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="最小相似度阈值（0-1）"
    )


class GetFuncCallsInput(BaseModel):
    """函数调用查询输入参数"""
    function_name: str = Field(
        description="要查询的函数名称"
    )
    file_path: Optional[str] = Field(
        default=None,
        description="可选，限制在特定文件中查询"
    )
    max_results: int = Field(
        default=10,
        ge=1,
        le=50,
        description="最大返回结果数"
    )


# ============================================================================
# RAG 查询工具
# ============================================================================

class RagQueryTool(AgentTool):
    """
    RAG 语义搜索工具

    使用向量数据库进行语义搜索，找到与查询相关的代码片段
    """

    def __init__(
        self,
        retriever: CodeRetriever,
    ):
        """
        初始化工具

        Args:
            retriever: 代码检索器实例
        """
        super().__init__()
        self.retriever = retriever
        self._owns_retriever = False  # 标记是否拥有 retriever（需要关闭）

    def close(self):
        """关闭工具和底层资源"""
        try:
            if self._owns_retriever and hasattr(self.retriever, 'close'):
                self.retriever.close()
                logger.debug("RagQueryTool: closed owned retriever")
        except Exception as e:
            logger.warning(f"Error closing RagQueryTool: {e}")

    def __del__(self):
        """析构函数，确保资源被释放"""
        self.close()

    @property
    def name(self) -> str:
        return "rag_query"

    @property
    def description(self) -> str:
        return """使用语义搜索查找相关代码片段。

使用场景:
- 查找特定功能的代码实现
- 搜索安全敏感的代码模式
- 定位数据库查询代码
- 寻找用户输入处理代码
- 发现潜在漏洞的代码区域

Args:
    query: 自然语言查询，如"用户登录认证代码"、"数据库查询"
    top_k: 返回结果数量（默认5，最多20）
    filter_language: 可选，过滤编程语言
    min_score: 最小相似度阈值（0-1）

注意:
- 使用自然语言描述查询，效果更好
- 返回按相似度排序的代码片段
- 包含文件路径和行号便于定位

示例查询:
- "SQL 查询代码"
- "用户输入验证"
- "文件上传处理"
- "密码加密"
- "命令执行"
"""

    @property
    def args_schema(self):
        return RagQueryInput

    async def _execute(
        self,
        query: str,
        top_k: int = 5,
        filter_language: Optional[str] = None,
        min_score: float = 0.0,
        **kwargs
    ) -> ToolResult:
        """执行 RAG 查询"""
        try:
            # 参数验证
            if not query or not query.strip():
                return ToolResult(
                    success=False,
                    error="查询不能为空"
                )

            # 执行检索
            results = self.retriever.retrieve(query, top_k=top_k * 2)  # 获取更多结果用于过滤

            # 应用过滤
            filtered_results = []
            for result in results:
                # 语言过滤
                if filter_language and result.language != filter_language:
                    continue

                # 相似度过滤
                if result.score < min_score:
                    continue

                filtered_results.append(result)

                # 达到目标数量
                if len(filtered_results) >= top_k:
                    break

            if not filtered_results:
                return ToolResult(
                    success=True,
                    data=f"未找到与查询相关的代码。\n\n查询: {query}",
                    metadata={
                        "query": query,
                        "results_count": 0,
                        "filter_language": filter_language,
                    }
                )

            # 格式化输出
            output_parts = [
                f"🔍 RAG 检索结果 - 查询: {query}\n",
                f"找到 {len(filtered_results)} 个相关代码块:\n"
            ]

            for i, result in enumerate(filtered_results, 1):
                # 相似度图标
                if result.score >= 0.8:
                    score_icon = "🟢"
                elif result.score >= 0.6:
                    score_icon = "🟡"
                else:
                    score_icon = "🟠"

                output_parts.append(
                    f"\n{score_icon} 结果 {i}: {result.file_path}:{result.start_line}-{result.end_line}\n"
                    f"   相似度: {result.score:.2%} | 语言: {result.language}\n"
                )

                # 添加代码片段（截断到合理长度）
                content_lines = result.content.split('\n')
                max_lines = 15  # 最多显示15行
                if len(content_lines) > max_lines:
                    preview = '\n   '.join(content_lines[:max_lines])
                    preview += f"\n   ... (还有 {len(content_lines) - max_lines} 行)"
                else:
                    preview = '\n   '.join(content_lines)

                output_parts.append(f"   代码:\n   {preview}")

            # 添加提示
            output_parts.append(
                f"\n💡 提示: 使用 read_file 工具读取完整文件内容进行深入分析"
            )

            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    "query": query,
                    "results_count": len(filtered_results),
                    "filter_language": filter_language,
                    "results": [
                        {
                            "file_path": r.file_path,
                            "start_line": r.start_line,
                            "end_line": r.end_line,
                            "score": r.score,
                            "language": r.language,
                        }
                        for r in filtered_results
                    ]
                }
            )

        except Exception as e:
            logger.error(f"rag_query 错误: {e}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"RAG 查询失败: {str(e)}"
            )


# ============================================================================
# 工厂函数
# ============================================================================

def create_rag_tools(
    project_root: Optional[str] = None,
    retriever: Optional[CodeRetriever] = None,
) -> Dict[str, AgentTool]:
    """
    创建所有 RAG 工具

    Args:
        project_root: 项目根目录（可选，用于创建默认检索器）
        retriever: 代码检索器实例（可选，如果提供则优先使用）

    Returns:
        工具字典
    """
    # 如果提供了 retriever，直接使用
    if retriever is None:
        # 否则创建默认检索器
        # 使用项目根目录下的 chroma_db
        import os
        from ...rag.embeddings import EmbeddingService

        persist_dir = os.path.join(project_root, "chroma_db") if project_root else None

        # 创建 EmbeddingService（用于手动 embedding 查询文本）
        embedding_service = EmbeddingService()

        retriever = CodeRetriever(
            collection_name="code_index",
            persist_directory=persist_dir,
            embedding_service=embedding_service  # 传入 embedding_service
        )

    tools = {}

    rag_tool = RagQueryTool(
        retriever=retriever,
    )

    # 如果是我们自己创建的 retriever，标记工具需要负责关闭
    if retriever is not None and project_root is not None:
        rag_tool._owns_retriever = True

    tools["rag_query"] = rag_tool

    return tools


__all__ = [
    "RagQueryTool",
    "create_rag_tools",
]
