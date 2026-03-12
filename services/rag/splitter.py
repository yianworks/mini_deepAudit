"""
代码切片器 - 将长代码切割成适合向量化的小块

采用简单的基于行数的切片策略，支持重叠
"""
import re
import logging
from typing import List, Dict, Any
from config import get_settings

logger = logging.getLogger(__name__)


class CodeSplitter:
    """代码切片器"""

    def __init__(
        self,
        chunk_size: int = None,
        chunk_overlap: int = None,
    ):
        """
        初始化代码切片器

        Args:
            chunk_size: 代码块大小（字符数）
            chunk_overlap: 代码块重叠大小（字符数）
        """
        settings = get_settings()
        self.chunk_size = chunk_size or settings.chunk_size
        self.chunk_overlap = chunk_overlap or settings.chunk_overlap

    def split_code(
        self,
        code: str,
        file_path: str = "",
        language: str = "python",
    ) -> List[Dict[str, Any]]:
        """
        将代码切割成小块

        Args:
            code: 代码内容
            file_path: 文件路径（用于元数据）
            language: 编程语言

        Returns:
            代码块列表，每个块包含：
            - content: 代码内容
            - file_path: 文件路径
            - start_line: 起始行号
            - end_line: 结束行号
            - language: 编程语言
        """
        chunks = []

        # 按行分割
        lines = code.split('\n')
        total_lines = len(lines)

        # 计算每块的行数（基于 chunk_size 估算）
        # 假设平均每行 50 个字符
        lines_per_chunk = max(1, self.chunk_size // 50)
        overlap_lines = max(0, self.chunk_overlap // 50)

        start = 0
        chunk_id = 0

        while start < total_lines:
            end = min(start + lines_per_chunk, total_lines)

            # 提取代码块
            chunk_lines = lines[start:end]
            chunk_content = '\n'.join(chunk_lines)

            # 创建代码块
            chunk = {
                "chunk_id": f"{file_path}_{chunk_id}" if file_path else f"chunk_{chunk_id}",
                "content": chunk_content,
                "file_path": file_path,
                "start_line": start + 1,  # 行号从 1 开始
                "end_line": end,
                "language": language,
                "metadata": {
                    "total_lines": total_lines,
                    "chunk_index": chunk_id,
                }
            }

            chunks.append(chunk)
            chunk_id += 1

            if end >= total_lines:
                break

            next_start = end - overlap_lines

            if next_start <= start:
                start += 1
            else:
                start = next_start
            # ------------------------

        logger.info(f"Split {file_path} into {len(chunks)} chunks")

        return chunks

    def split_file(
        self,
        file_path: str,
        language: str = "python",
    ) -> List[Dict[str, Any]]:
        """
        读取文件并切片

        Args:
            file_path: 文件路径
            language: 编程语言（自动检测）

        Returns:
            代码块列表
        """
        try:
            # 尝试多种编码方式读取文件
            code = None
            encodings = ['utf-8', 'gbk', 'gb2312', 'gb18030', 'latin-1']

            for encoding in encodings:
                try:
                    with open(file_path, 'r', encoding=encoding) as f:
                        code = f.read()
                    logger.debug(f"Successfully read {file_path} with {encoding} encoding")
                    break
                except (UnicodeDecodeError, UnicodeError):
                    continue

            # 如果所有编码都失败，使用 errors='ignore' 作为最后手段
            if code is None:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    code = f.read()
                logger.warning(f"Read {file_path} with utf-8 errors='ignore' (some characters may be lost)")

            # 自动检测语言
            if language == "python":
                if file_path.endswith('.js'):
                    language = "javascript"
                elif file_path.endswith('.ts'):
                    language = "typescript"
                elif file_path.endswith('.go'):
                    language = "go"
                elif file_path.endswith('.java'):
                    language = "java"
                elif file_path.endswith('.php'):
                    language = "php"

            return self.split_code(code, file_path, language)

        except Exception as e:
            logger.error(f"Failed to split file {file_path}: {e}")
            return []
