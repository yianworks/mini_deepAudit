"""
Mini-DeepAudit CLI 入口

Usage:
    python main.py --target ./vulnerable_project --output report.md
    python main.py --target ./project --agent recon --debug
"""
import asyncio
import sys
import os
import logging

# 设置 UTF-8 编码（修复 Windows 控制台显示问题）
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


try:
    import click
    from services.agent.agents import (
        ReconAgent,
        AnalysisAgent,
        DataflowVerifier,
        OrchestratorAgent,
    )
    from services.report import ReportGenerator
    from services.llm.service import LLMService
    from services.agent.tools import create_file_tools, create_rag_tools, create_knowledge_tools, create_dataflow_tools
    from services.rag import CodeIndexer
except ImportError as e:
    print(f"Import error: {e}")
    print("Please ensure all dependencies are installed:")
    print("  pip install -r requirements.txt")
    sys.exit(1)


# 配置日志
def setup_logging(debug: bool = False, verbose: bool = False):
    """
    配置日志系统

    - 控制台：只显示 WARNING 及以上级别（避免大量 INFO 日志干扰）
    - 文件：记录重要日志（过滤掉 LiteLLM 的 DEBUG 日志）
    """
    import sys
    import logging

    # 创建根日志记录器
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)  # 默认 INFO 级别

    # 清除现有处理器
    root_logger.handlers.clear()

    # 日志格式（不带颜色）
    log_format = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%H:%M:%S'
    )

    # 控制台处理器 - 只显示 WARNING 及以上
    console_level = logging.DEBUG if debug else logging.WARNING
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(console_level)
    console_handler.setFormatter(log_format)
    root_logger.addHandler(console_handler)

    # 为索引模块添加单独的 INFO 级别控制台处理器（显示索引进度）
    index_modules = [
        'services.rag.indexer',
        'services.rag.embeddings',
        'services.rag.splitter',
    ]
    index_console_handler = logging.StreamHandler(sys.stdout)
    index_console_handler.setLevel(logging.INFO)
    index_console_handler.setFormatter(log_format)
    for module_name in index_modules:
        module_logger = logging.getLogger(module_name)
        module_logger.addHandler(index_console_handler)
        # 确保不会传播到根记录器（避免重复）
        module_logger.propagate = False

    # 文件处理器 - 记录 INFO 及以上（过滤 DEBUG）
    from config import get_settings
    settings = get_settings()
    log_file = settings.log_file
    file_handler = logging.FileHandler(log_file, encoding='utf-8')
    file_handler.setLevel(logging.INFO)  # 只记录 INFO 及以上
    file_handler.setFormatter(log_format)
    root_logger.addHandler(file_handler)

    # 禁用 LiteLLM 的 DEBUG 日志（这些日志太详细）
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
        llm_logger.setLevel(logging.WARNING)  # 只记录 WARNING 及以上
        llm_logger.propagate = False  # 不传播到父记录器

    # 设置特定模块的日志级别
    if not debug:
        # 这些模块的 INFO 日志保持正常
        for module_name in ['services.llm.service', 'services.agent.agents.base',
                            'services.agent.json_parser', 'services.agent.agents.recon',
                            'services.agent.agents.analysis', 'services.agent.agents.verification',
                            'services.agent.agents.orchestrator',
                            # RAG 索引相关模块 - 显示索引进度
                            'services.rag.indexer', 'services.rag.splitter', 'services.rag.embeddings',
                            '__main__']:  # main.py 自己的日志
            module_logger = logging.getLogger(module_name)
            module_logger.setLevel(logging.INFO)
            module_logger.propagate = True


# 初始化日志（默认配置，稍后在 main 函数中会根据参数重新配置）
setup_logging()
logger = logging.getLogger(__name__)


def print_progress(stage: str, message: str = ""):
    """
    打印进度信息（直接输出到控制台，不受日志级别影响）

    Args:
        stage: 当前阶段
        message: 详细信息
    """
    stage_icons = {
        "recon": "🔍",
        "analysis": "🔬",
        "verification": "✅",
        "report": "📝",
        "done": "🎉",
        "error": "❌",
    }
    icon = stage_icons.get(stage, "▶")
    stage_name = {
        "recon": "侦察阶段",
        "analysis": "分析阶段",
        "verification": "验证阶段",
        "report": "生成报告",
        "done": "审计完成",
        "error": "审计失败",
    }.get(stage, stage)

    print(f"  {icon} {stage_name}{' - ' + message if message else ''}")


def index_project_code(project_path: str, max_files: int = 200) -> bool:
    """
    索引项目代码到 ChromaDB

    Args:
        project_path: 项目根目录
        max_files: 最大索引文件数量（避免过慢）

    Returns:
        是否成功索引
    """
    import os

    # 支持的文件扩展名
    SUPPORTED_EXTENSIONS = {
        # Python
        '.py', '.pyw',
        # JavaScript/TypeScript
        '.js', '.jsx', '.ts', '.tsx', '.mjs',
        # PHP
        '.php', '.phtml',
        # Java
        '.java', '.kt', '.scala',
        # Go
        '.go',
        # Rust
        '.rs',
        # C/C++
        '.c', '.cpp', '.cc', '.cxx', '.h', '.hpp',
        # C#
        '.cs',
        # Ruby
        '.rb',
        # Swift
        '.swift',
        # Shell
        '.sh', '.bash', '.zsh',
        # SQL
        '.sql',
        # 配置文件
        '.json', '.yaml', '.yml', '.toml', '.ini', '.cfg', '.conf',
    }

    try:
        logger.info("开始索引项目代码...")

        # 创建索引器
        persist_dir = os.path.join(project_path, "chroma_db")
        indexer = CodeIndexer(
            collection_name="code_index",
            persist_directory=persist_dir
        )

        # 检查是否已有索引数据
        existing_count = indexer.get_chunk_count()
        if existing_count > 0:
            logger.info(f"发现已有索引数据 ({existing_count} 个代码块)，跳过索引")
            return True

        # 收集需要索引的文件
        import sys
        files_to_index = []
        ignored_dirs = {
            # 依赖和构建目录
            "node_modules", "vendor", "dist", "build", ".git",
            "__pycache__", ".pytest_cache", "coverage", ".nyc_output",
            ".vscode", ".idea", ".vs", "target", "venv", "env", ".venv",
            "site-packages", "egg-info", "chroma_db",
            # 静态资源目录（不需要索引）
            "static", "public", "assets", "resource", "resources",
            "css", "js", "images", "fonts", "media", "img", "upload",
            "uploads", "storage", "cache", "logs", "temp", "tmp",
            # 其他常见忽略目录
            ".next", ".nuxt", "out", "bin", "obj", "__MACOSX",
        }

        for root, dirs, files in os.walk(project_path):
            # 过滤掉忽略的目录
            dirs[:] = [d for d in dirs if d not in ignored_dirs and not d.startswith('.')]

            for filename in files:
                # 检查文件扩展名
                ext = os.path.splitext(filename)[1].lower()
                if ext in SUPPORTED_EXTENSIONS:
                    file_path = os.path.join(root, filename)
                    files_to_index.append(file_path)

                    # 显示收集进度（每 50 个文件显示一次）
                    if len(files_to_index) % 50 == 0:
                        print(f"\r  📁 收集文件: {len(files_to_index)} 个", end='', file=sys.stdout, flush=True)

                    # 限制数量
                    if len(files_to_index) >= max_files:
                        logger.info(f"达到最大文件数量限制 ({max_files})，停止收集")
                        break

            if len(files_to_index) >= max_files:
                break

        # 文件收集完成
        print()  # 换行

        if not files_to_index:
            logger.warning("未找到需要索引的代码文件")
            return False

        logger.info(f"找到 {len(files_to_index)} 个文件，开始索引...")

        # 执行索引
        indexer.index_files(files_to_index, batch_size=10)

        indexed_count = indexer.get_chunk_count()
        logger.info(f"索引完成！共索引 {indexed_count} 个代码块")

        return True

    except Exception as e:
        logger.error(f"索引项目代码失败: {e}")
        import traceback
        logger.debug(traceback.format_exc())
        return False


@click.command()
@click.option(
    '--target',
    required=True,
    type=click.Path(exists=True),
    help='要审计的项目路径'
)
@click.option(
    '--output',
    default='audit_report.md',
    help='报告输出路径 (默认: audit_report.md)'
)
@click.option(
    '--model',
    default='gpt-4',
    help='LLM 模型 (默认: gpt-4)'
)
@click.option(
    '--api-key',
    default='',
    help='LLM API Key'
)
@click.option(
    '--agent',
    type=click.Choice(['recon', 'analysis', 'verification', 'full']),
    default='full',
    help='指定运行的 Agent (默认: full - 完整审计)'
)
@click.option(
    '--skip-recon',
    is_flag=True,
    help='跳过侦察阶段'
)
@click.option(
    '--skip-analysis',
    is_flag=True,
    help='跳过分析阶段'
)
@click.option(
    '--skip-verification',
    is_flag=True,
    help='跳过验证阶段'
)
@click.option(
    '--language',
    type=click.Choice(['zh', 'en']),
    default='zh',
    help='报告语言 (默认: zh)'
)
@click.option(
    '--debug',
    is_flag=True,
    help='调试模式'
)
@click.option(
    '--no-rag',
    is_flag=True,
    help='不使用 RAG（仅适用于 analysis agent）'
)
def main(target, output, model, api_key, agent, skip_recon, skip_analysis,
         skip_verification, language, debug, no_rag):
    """
    Mini-DeepAudit - 基于 Multi-Agent 的代码安全审计工具

    示例:
        # 完整审计
        python main.py --target ./my_project --output report.md

        # 仅侦察
        python main.py --target ./my_project --agent recon

        # 跳过验证阶段
        python main.py --target ./my_project --skip-verification

        # 英文报告
        python main.py --target ./my_project --language en
    """
    # 重新配置日志（根据命令行参数）
    from config import get_settings
    settings = get_settings()
    setup_logging(debug=debug, verbose=settings.verbose)

    # 打印启动信息
    print()
    print("┌" + "─" * 48 + "┐")
    print("│" + " " * 10 + "Mini-DeepAudit" + " " * 10 + "│")
    print("│" + " " * 12 + "代码安全审计" + " " * 12 + "│")
    print("└" + "─" * 48 + "┘")
    print()
    print(f"  📁 项目: {os.path.basename(target)}")
    print(f"  🤖 模型: {model}")
    print(f"  📋 模式: {agent}")
    print()

    if debug:
        logger.debug("Debug mode enabled")

    # 获取绝对路径
    project_path = os.path.abspath(target)
    output_path = os.path.abspath(output)

    logger.info(f"Mini-DeepAudit 启动")
    logger.info(f"项目路径: {project_path}")
    logger.info(f"输出路径: {output_path}")
    logger.info(f"Agent 模式: {agent}")

    # 运行审计
    try:
        result = asyncio.run(run_audit(
            project_path=project_path,
            output_path=output_path,
            model=model,
            api_key=api_key,
            agent=agent,
            skip_recon=skip_recon,
            skip_analysis=skip_analysis,
            skip_verification=skip_verification,
            language=language,
            no_rag=no_rag,
        ))

        if result.get("success"):
            logger.info("审计完成!")
            print_summary(result, output_path)
        else:
            logger.error(f"审计失败: {result.get('error', 'Unknown error')}")
            sys.exit(1)

    except KeyboardInterrupt:
        logger.info("用户中断")
        sys.exit(130)
    except Exception as e:
        logger.error(f"执行异常: {e}", exc_info=True)
        sys.exit(1)


async def run_audit(
    project_path: str,
    output_path: str,
    model: str,
    api_key: str,
    agent: str,
    skip_recon: bool,
    skip_analysis: bool,
    skip_verification: bool,
    language: str,
    no_rag: bool,
) -> dict:
    """
    运行审计

    Args:
        project_path: 项目路径
        output_path: 输出路径
        model: LLM 模型
        api_key: API Key
        agent: Agent 类型
        skip_recon: 跳过侦察
        skip_analysis: 跳过分析
        skip_verification: 跳过验证
        language: 报告语言
        no_rag: 不使用 RAG

    Returns:
        审计结果
    """
    # 初始化 LLM 服务
    llm_service = LLMService()
    if api_key:
        llm_service.api_key = api_key
    if model:
        llm_service.model = model

    # 创建工具
    file_tools = create_file_tools(project_root=project_path)
    all_tools = file_tools

    # RAG 工具（如果需要）
    rag_tools = {}
    if not no_rag and agent in ['analysis', 'verification', 'full']:
        # 先索引项目代码
        logger.info("检查项目代码索引...")
        index_success = index_project_code(project_path, max_files=200)

        # 初始化 RAG 工具
        logger.info("初始化 RAG 工具...")
        try:
            rag_tools = create_rag_tools(project_root=project_path)
            all_tools = {**all_tools, **rag_tools}

            if index_success:
                logger.info("RAG 工具初始化完成（已索引项目代码）")
            else:
                logger.info("RAG 工具初始化完成（无索引数据，将使用基础工具）")
        except Exception as e:
            logger.warning(f"RAG 初始化失败: {e}，将不使用语义搜索")
            if agent == 'analysis':
                logger.warning("Analysis Agent 建议 RAG，但可以继续使用其他工具")

    # 知识库工具
    knowledge_tools = create_knowledge_tools()
    all_tools = {**all_tools, **knowledge_tools}

    # 数据流分析工具
    dataflow_tools = create_dataflow_tools(llm_service)
    all_tools = {**all_tools, **dataflow_tools}

    # 根据 agent 模式执行
    if agent == 'recon':
        return await run_recon_only(
            llm_service, project_path, all_tools
        )

    elif agent == 'analysis':
        return await run_analysis_only(
            llm_service, project_path, all_tools, skip_recon
        )

    elif agent == 'verification':
        return await run_verification_only(
            llm_service, project_path, all_tools
        )

    else:  # full
        return await run_full_audit(
            llm_service,
            project_path,
            output_path,
            all_tools,
            skip_recon,
            skip_analysis,
            skip_verification,
            language,
        )


async def run_full_audit(
    llm_service,
    project_path: str,
    output_path: str,
    tools: dict,
    skip_recon: bool,
    skip_analysis: bool,
    skip_verification: bool,
    language: str,
) -> dict:
    """运行完整审计"""
    print()
    print_progress("recon", "开始项目侦察...")

    logger.info("开始完整审计流程")

    # 创建 Orchestrator
    orchestrator = OrchestratorAgent(
        llm_service=llm_service,
        project_root=project_path,
        tools=tools,
    )

    # 执行审计
    result = await orchestrator.run_audit(
        skip_recon=skip_recon,
        skip_analysis=skip_analysis,
        skip_verification=skip_verification,
    )

    if not result.get("success"):
        print_progress("error", result.get("error", "审计失败"))
        return result

    # 生成报告
    print_progress("report", "生成审计报告...")
    logger.info("生成审计报告...")
    generator = ReportGenerator(output_language=language)

    # 收集元数据
    metadata = {
        "audit_time": result.get("duration_seconds", 0),
        "generated_at": result.get("verification_result", {}).get("timestamp", ""),
        "model": llm_service.model,
        "recon_result": result.get("recon_result", {}),
    }

    report = generator.generate_markdown(
        project_path=project_path,
        findings=result.get("final_findings", []),
        statistics=result.get("statistics", {}),
        metadata=metadata,
    )

    # 保存报告
    generator.save_report(report, output_path)
    logger.info(f"报告已保存: {output_path}")

    # 审计完成
    print_progress("done")

    return result


async def run_recon_only(llm_service, project_path, tools):
    """仅运行侦察"""
    logger.info("模式: 仅侦察")

    recon = ReconAgent(
        llm_service=llm_service,
        project_root=project_path,
        tools=tools,
    )

    result = await recon.execute()
    return result


async def run_analysis_only(llm_service, project_path, tools, skip_recon):
    """仅运行分析"""
    logger.info("模式: 仅分析")

    analysis = AnalysisAgent(
        llm_service=llm_service,
        project_root=project_path,
        tools=tools,
    )

    # 如果没有跳过侦察，先运行侦察
    if not skip_recon:
        logger.info("先运行侦察...")
        recon = ReconAgent(
            llm_service=llm_service,
            project_root=project_path,
            tools=tools,
        )
        recon_result = await recon.execute()

        if recon_result.get("success"):
            # 传递给分析阶段
            from services.agent.core.state import TaskHandoff

            handoff = TaskHandoff(
                from_agent="ReconAgent",
                to_agent="AnalysisAgent",
                summary="侦察完成",
                context_data=recon_result.get("recon_data", {}),
            )
            analysis.receive_handoff(handoff)

    result = await analysis.execute()
    return result


async def run_verification_only(llm_service, project_path, tools):
    """仅运行验证"""
    logger.info("模式: 仅验证")
    logger.warning("验证模式需要手动提供漏洞列表")
    return {
        "success": False,
        "error": "验证模式需要手动提供漏洞列表，请使用 full 模式",
    }


def print_summary(result: dict, output_path: str = "audit_report.md"):
    """打印审计摘要"""
    # 缩短文件路径显示
    def short_path(path: str, max_len: int = 40) -> str:
        if len(path) <= max_len:
            return path
        return "..." + path[-(max_len - 3):]

    print()
    print("┌" + "─" * 48 + "┐")
    print("│" + " " * 14 + "审计结果摘要" + " " * 14 + "│")
    print("└" + "─" * 48 + "┘")
    print()

    statistics = result.get("statistics", {})
    findings = result.get("final_findings", [])

    # 统计信息
    total = len(findings)
    by_severity = statistics.get("by_severity", {})

    # 严重程度图标
    icons = {
        "critical": "🔴",
        "high": "🟠",
        "medium": "🟡",
        "low": "🟢"
    }

    # 发现漏洞总数
    if total > 0:
        print(f"  发现漏洞: {total} 个")
        print()

        # 按严重程度统计
        if by_severity:
            print("  严重程度分布:")
            for sev in ["critical", "high", "medium", "low"]:
                count = by_severity.get(sev, 0)
                if count > 0:
                    icon = icons.get(sev, "⚪")
                    print(f"    {icon} {sev.upper()}: {count}")
    else:
        print("  ✅ 未发现安全漏洞")
        print()

    print()
    print(f"  📄 详细报告: {short_path(output_path)}")
    print()


if __name__ == '__main__':
    main()
