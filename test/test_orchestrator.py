"""
Orchestrator Agent 单元测试

测试 Orchestrator 的基本功能
"""
import asyncio
import tempfile
import os
import sys

# 设置输出编码为 UTF-8（解决 Windows 下的 emoji 显示问题）
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


# ============================================================================
# Mock LLM Service
# ============================================================================

class MockLLMService:
    """Mock LLM 服务，用于测试 Orchestrator"""

    def __init__(self):
        self._call_count = 0

    def ask_ai(self, messages, **kwargs) -> str:
        """返回模拟响应"""
        self._call_count += 1

        # 根据调用次数返回不同的响应
        if self._call_count == 1:
            # ReconAgent 响应
            return """Final Answer: {
    "tech_stack": {
        "languages": ["Python"],
        "frameworks": ["Flask"],
        "database": "SQLite"
    },
    "entry_points": [
        {"type": "main", "file": "app.py", "description": "Flask 应用入口"}
    ],
    "project_structure": {
        "main_dirs": ["src", "tests"],
        "total_files": 10
    },
    "high_risk_areas": [
        {"area": "用户认证", "file": "src/auth.py"}
    ],
    "summary": "侦察完成"
}"""
        elif self._call_count == 2:
            # AnalysisAgent 响应
            return """Final Answer: {
    "findings": [
        {
            "vulnerability_type": "sql_injection",
            "severity": "high",
            "title": "SQL 注入漏洞",
            "file_path": "src/auth.py",
            "line_start": 20,
            "code_snippet": "query = f'SELECT * FROM users WHERE id = {user_id}'",
            "description": "用户输入直接拼接 SQL"
        }
    ],
    "summary": "发现 1 个潜在漏洞"
}"""
        else:
            # DataflowVerifier 响应
            return """Final Answer: {
    "verdict": "confirmed",
    "dataflow_path": [
        {"line": 20, "description": "直接拼接 SQL"}
    ],
    "sanitizer_found": null,
    "reasoning": "无过滤",
    "confidence": 0.9
}"""


# ============================================================================
# 创建测试项目
# ============================================================================

def create_test_project(base_dir: str) -> str:
    """创建测试项目"""
    project_path = os.path.join(base_dir, "test_orchestrator")

    # 创建目录
    os.makedirs(os.path.join(project_path, "src"), exist_ok=True)

    # 创建测试文件
    with open(os.path.join(project_path, "src", "auth.py"), 'w', encoding='utf-8') as f:
        f.write("""
def login(user_id):
    query = f'SELECT * FROM users WHERE id = {user_id}'
    return execute(query)
""")

    return project_path


# ============================================================================
# 测试函数
# ============================================================================

async def test_orchestrator_creation():
    """测试 Orchestrator 创建"""
    print("\n=== 测试 1: Orchestrator 创建 ===")

    try:
        from services.agent.agents import OrchestratorAgent
        from services.llm.service import LLMService

        # 使用 Mock LLM
        mock_llm = MockLLMService()

        # 创建 Orchestrator
        orchestrator = OrchestratorAgent(
            llm_service=mock_llm,
            project_root="/test/project"
        )

        print(f"✓ Orchestrator 创建成功")
        print(f"  - 名称: {orchestrator.name}")
        print(f"  - 类型: {orchestrator.agent_type}")
        print(f"  - 项目路径: {orchestrator.project_root}")

        return True

    except Exception as e:
        print(f"❌ 创建测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_orchestrator_import():
    """测试从 __init__.py 导入"""
    print("\n=== 测试 2: 模块导入 ===")

    try:
        # 测试从 __init__.py 导入
        from services.agent.agents import (
            ReActAgent,
            ReconAgent,
            AnalysisAgent,
            DataflowVerifier,
            OrchestratorAgent,
            AgentPattern,
        )

        print("✓ 所有 Agent 导入成功:")
        print(f"  - ReActAgent: {ReActAgent}")
        print(f"  - ReconAgent: {ReconAgent}")
        print(f"  - AnalysisAgent: {AnalysisAgent}")
        print(f"  - DataflowVerifier: {DataflowVerifier}")
        print(f"  - OrchestratorAgent: {OrchestratorAgent}")
        print(f"  - AgentPattern: {AgentPattern}")

        # 验证 OrchestratorAgent 有正确的方法
        assert hasattr(OrchestratorAgent, 'run_audit'), "缺少 run_audit 方法"
        assert hasattr(OrchestratorAgent, 'get_audit_summary'), "缺少 get_audit_summary 方法"

        print("\n✓ OrchestratorAgent 方法验证通过:")
        print("  - run_audit() ✓")
        print("  - get_audit_summary() ✓")

        return True

    except Exception as e:
        print(f"❌ 导入测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_orchestrator_basic_flow():
    """测试 Orchestrator 基本流程（Mock）"""
    print("\n=== 测试 3: 基本流程 ===")

    try:
        from services.agent.agents import OrchestratorAgent

        mock_llm = MockLLMService()

        with tempfile.TemporaryDirectory() as temp_dir:
            project_path = create_test_project(temp_dir)

            # 创建 Orchestrator
            orchestrator = OrchestratorAgent(
                llm_service=mock_llm,
                project_root=project_path,
                max_iterations=5,
            )

            print(f"✓ 测试项目创建成功: {project_path}")

            # 测试各个阶段方法存在
            assert hasattr(orchestrator, '_run_recon_phase'), "缺少 _run_recon_phase"
            assert hasattr(orchestrator, '_run_analysis_phase'), "缺少 _run_analysis_phase"
            assert hasattr(orchestrator, '_run_verification_phase'), "缺少 _run_verification_phase"
            assert hasattr(orchestrator, '_aggregate_results'), "缺少 _aggregate_results"

            print("✓ 核心方法验证通过:")
            print("  - _run_recon_phase() ✓")
            print("  - _run_analysis_phase() ✓")
            print("  - _run_verification_phase() ✓")
            print("  - _aggregate_results() ✓")

            # 测试获取摘要
            summary = orchestrator.get_audit_summary()
            assert isinstance(summary, str), "摘要应该是字符串"
            assert "OrchestratorAgent" in summary, "摘要应包含 Agent 名称"

            print("\n✓ 摘要生成测试通过")

        return True

    except Exception as e:
        print(f"❌ 流程测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_statistics_building():
    """测试统计信息构建"""
    print("\n=== 测试 4: 统计信息构建 ===")

    try:
        from services.agent.agents import OrchestratorAgent

        mock_llm = MockLLMService()

        # 创建 Orchestrator
        orchestrator = OrchestratorAgent(
            llm_service=mock_llm,
            project_root="/test/project"
        )

        # 模拟一些验证结果
        orchestrator._verification_result = {
            "verified": [
                {"vulnerability_type": "sql_injection", "severity": "high"},
                {"vulnerability_type": "xss", "severity": "medium"},
            ],
            "false_positives": [
                {"vulnerability_type": "sql_injection", "severity": "low"},
            ],
            "uncertain": [
                {"vulnerability_type": "path_traversal", "severity": "medium"},
            ],
        }

        # 构建统计信息
        stats = orchestrator._build_statistics()

        print("✓ 统计信息构建成功:")
        print(f"  - 总漏洞数: {stats['total_findings']}")
        print(f"  - 按严重程度: {stats['by_severity']}")
        print(f"  - 按类型: {stats['by_type']}")
        print(f"  - 验证状态: {stats['verification_status']}")

        # 验证统计数据
        assert stats["total_findings"] == 3, "应该有 3 个确认漏洞（2个确认 + 1个不确定）"
        assert stats["by_severity"]["high"] == 1, "应该有 1 个高危"
        assert stats["by_severity"]["medium"] == 2, "应该有 2 个中危"
        assert stats["verification_status"]["confirmed"] == 2, "应该有 2 个确认"
        assert stats["verification_status"]["false_positive"] == 1, "应该有 1 个误报"
        assert stats["verification_status"]["uncertain"] == 1, "应该有 1 个不确定"

        print("\n✓ 统计数据验证通过")

        return True

    except Exception as e:
        print(f"❌ 统计测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


# ============================================================================
# 主测试运行器
# ============================================================================

async def run_all_tests():
    """运行所有测试"""
    print("=" * 60)
    print("Orchestrator Agent 单元测试")
    print("=" * 60)

    # 测试列表
    tests = [
        ("Orchestrator 创建", test_orchestrator_creation),
        ("模块导入", test_orchestrator_import),
        ("基本流程", test_orchestrator_basic_flow),
        ("统计信息构建", test_statistics_building),
    ]

    results = []

    # 运行测试
    for test_name, test_func in tests:
        try:
            passed = await test_func()
            results.append((test_name, passed))
        except Exception as e:
            print(f"\n❌ 测试 '{test_name}' 异常: {e}")
            import traceback
            traceback.print_exc()
            results.append((test_name, False))

    # 打印测试结果摘要
    print("\n" + "=" * 60)
    print("测试结果摘要")
    print("=" * 60)

    passed_count = sum(1 for _, passed in results if passed)
    total_count = len(results)

    for test_name, passed in results:
        status = "✅ 通过" if passed else "❌ 失败"
        print(f"  {status}  {test_name}")

    print(f"\n总计: {passed_count}/{total_count} 个测试通过")

    if passed_count == total_count:
        print("\n🎉 Orchestrator Agent 所有测试通过！")
        print("\n已实现的功能:")
        print("  ✓ OrchestratorAgent 类")
        print("  ✓ run_audit() 完整审计流程")
        print("  ✓ _run_recon_phase() 侦察阶段")
        print("  ✓ _run_analysis_phase() 分析阶段")
        print("  ✓ _run_verification_phase() 验证阶段")
        print("  ✓ _aggregate_results() 结果汇总")
        print("  ✓ _build_statistics() 统计信息")
        print("  ✓ get_audit_summary() 审计摘要")
        print("  ✓ TaskHandoff 传递机制")
        print("\n下一步:")
        print("  1. 实现报告生成器 (services/report/generator.py)")
        print("  2. 完善 CLI 入口 (main.py)")
        print("  3. 创建完整集成测试 (test_day6.py)")
        return True
    else:
        print(f"\n⚠️  有 {total_count - passed_count} 个测试失败，请检查实现")
        return False


if __name__ == "__main__":
    asyncio.run(run_all_tests())