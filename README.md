<div align="center">

# 🔍 Mini-DeepAudit

### **轻量级 Multi-Agent 代码安全审计工具**

[![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![CLI](https://img.shields.io/badge/Interface-CLI-important.svg)]()

**一个简单、可读、可调试的 AI 审计学习平台**

[English](#english-version) | [快速开始](#-快速开始) | [架构](#-核心架构) | [文档](#-文档)

</div>

---

## 📖 项目简介

`Mini-DeepAudit` 是基于 [DeepAudit](https://github.com/lintsinghua/DeepAudit) 核心思想的轻量级实践版本。本项目将企业级 Multi-Agent 审计平台的核心流程拆解为一个简洁易懂的 CLI 工具，专注于**代码安全审计的学习与实践**。

### 🎯 设计理念

> **"Keep It Simple, Make It Learnable"**

- **极简架构** — 去除复杂的前后端系统，专注核心审计链路
- **透明可调试** — 每个阶段独立可运行，日志清晰完整
- **完整闭环** — Recon → Analysis → Verification → Report 全流程可追溯
- **学习友好** — 保留从 Day1 到 Day6 的完整演进文档

---

## ✨ 核心特性

| 特性 | 说明 |
|:---|:---|
| 🤖 **Multi-Agent 编排** | Orchestrator / Recon / Analysis / DataflowVerifier 协作 |
| 🧠 **RAG 检索增强** | ChromaDB 向量化存储，智能代码片段检索 |
| 🔍 **静态代码分析** | 支持 Python/Java/JavaScript/Go 等多语言 |
| 📝 **多格式报告** | Markdown / JSON 双语报告生成 |
| 🛠️ **调试友好** | 分阶段运行，单 Agent 测试，详细日志输出 |
| ⚙️ **灵活配置** | 支持多种 LLM 提供商，本地/云端模型切换 |

---

## 🆚 与原项目对比

| 对比项 | [DeepAudit](https://github.com/lintsinghua/DeepAudit) | Mini-DeepAudit |
|:---|:---|:---|
| **定位** | 企业级审计平台 | 学习实践版本 |
| **架构** | 微服务 + Web UI | 单体 CLI 工具 |
| **部署** | Docker Compose 完整栈 | 本地 Python 环境 |
| **验证** | Docker 沙箱 PoC 执行 | 静态数据流分析 |
| **代码量** | 数万行 | 约 3000 行核心代码 |
| **上手难度** | 需配置完整环境 | 单机即可运行 |
| **适用场景** | 生产环境审计 | 学习/开发/二次开发 |

> **注**: 本项目仅供学习研究使用，如需生产环境部署，请使用原版 DeepAudit。

---

## 🏗️ 核心架构

### Agent 协作流程

```
┌─────────────────────────────────────────────────────────────────────┐
│                         OrchestratorAgent                           │
│                          (总指挥调度)                                │
└─────────────────────────────────────────────────────────────────────┘
          │
          ├─── ReconAgent ──────────────────────┐
          │    (侦察 - 识别技术栈与攻击面)        │
          │    ├─ list_files                    │
          │    ├─ detect_tech_stack             │
          │    └─ find_entry_points             │
          │                                      │
          ├─── AnalysisAgent ───────────────────┤
          │    (分析 - 结合 RAG 深度挖掘漏洞)    │
          │    ├─ rag_query                     │
          │    ├─ get_vuln_rules                │
          │    └─ dataflow_analysis             │
          │                                      │
          └─── DataflowVerifier ────────────────┘
               (验证 - 数据流分析过滤误报)
               └─ validate_sink_source
```

### 项目结构

```
mini_deepaudit/
├── main.py                    # CLI 入口
├── config.py                  # 配置管理
├── requirements.txt           # 依赖列表
├── .env.example               # 环境变量模板
├── services/
│   ├── llm/                   # LLM 服务封装
│   ├── rag/                   # RAG 检索服务
│   │   ├── indexer.py         # 代码索引
│   │   ├── embeddings.py      # 向量化
│   │   └── splitter.py        # 代码切片
│   ├── agent/
│   │   ├── agents/            # Agent 实现
│   │   │   ├── orchestrator.py
│   │   │   ├── recon.py
│   │   │   ├── analysis.py
│   │   │   └── dataflow_verifier.py
│   │   ├── tools/             # 工具函数
│   │   ├── prompts/           # 提示词模板
│   │   └── knowledge/         # 漏洞规则库
│   └── report/                # 报告生成
├── docs/                      # 演进文档 (Day1-Day6)
└── test/                      # 阶段测试用例
```

---

## 🚀 快速开始

### 环境要求

- **Python**: 3.8 或更高版本
- **LLM API**: 兼容 OpenAI 格式的 API (支持 GPT/Claude/DeepSeek/本地模型)
- **系统**: Windows / macOS / Linux

### 安装步骤

```bash
# 1. 克隆项目
git clone <your-repo-url>
cd mini_deepaudit

# 2. 创建虚拟环境
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS/Linux
# source .venv/bin/activate

# 3. 安装依赖
pip install -r requirements.txt
```

### 配置 API

```bash
# 复制配置模板
copy .env.example .env  # Windows
# cp .env.example .env  # macOS/Linux
```

编辑 `.env` 文件，填入你的 API 配置：

```env
# LLM 配置
API_KEY=your_api_key_here
API_BASE=https://api.openai.com/v1  # 或其他兼容 API
MODEL=gpt-4

# RAG Embedding 配置 (可选，与主模型共用)
API_KEY_RAG=your_api_key_here
API_BASE_RAG=https://api.openai.com/v1
```

### 运行审计

```bash
# 完整审计流程
python main.py --target "D:\path\to\project" --output "report.md"

# 分阶段运行 - 仅侦察
python main.py --target "D:\path\to\project" --agent recon

# 分阶段运行 - 仅分析
python main.py --target "D:\path\to\project" --agent analysis

# 跳过验证 (更快)
python main.py --target "D:\path\to\project" --skip-verification

# 英文报告
python main.py --target "D:\path\to\project" --language en

# 调试模式 (详细日志)
python main.py --target "D:\path\to\project" --debug
```

---

## 📊 支持的漏洞类型

| 类别 | 漏洞类型 |
|:---|:---|
| **注入类** | SQL 注入、命令注入、XPath 注入、LDAP 注入 |
| **跨站脚本** | 反射型 XSS、存储型 XSS、DOM XSS |
| **请求伪造** | SSRF、CSRF |
| **路径遍历** | 任意文件读/写、目录遍历 |
| **配置安全** | 硬编码密钥、弱加密算法、不安全配置 |
| **访问控制** | 权限绕过、越权访问、认证绕过 |
| **反序列化** | 不安全反序列化、对象注入 |

---

## 📚 文档与学习路径

### 推荐阅读顺序

1. **[Day1](docs/day1.md)** — 环境搭建与基础 Agent
2. **[Day2](docs/day2.md)** — ReconAgent 实现
3. **[Day3](docs/day3.md)** — AnalysisAgent 与 RAG
4. **[Day4](docs/day4.md)** — DataflowVerifier
5. **[Day5](docs/day5.md)** — 报告生成
6. **[Day6](docs/day6.md)** — 工程优化与修复

### 核心源码阅读

```python
# 入口流程
main.py → services/agent/agents/orchestrator.py

# Agent 实现
services/agent/agents/base.py          # 基类
services/agent/agents/recon.py         # 侦察
services/agent/agents/analysis.py      # 分析
services/agent/agents/dataflow_verifier.py  # 验证

# 工具与服务
services/agent/tools/                  # 工具函数
services/rag/                          # RAG 检索
services/llm/                          # LLM 封装
```

---

## ⚙️ 配置说明

### LLM 提供商支持

| 提供商 | API_BASE 示例 |
|:---|:---|
| OpenAI | `https://api.openai.com/v1` |
| Azure OpenAI | `https://your-resource.openai.azure.com/` |
| DeepSeek | `https://api.deepseek.com/v1` |
| 通义千问 | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| Ollama (本地) | `http://localhost:11434/v1` |

### 调优参数

在 `.env` 或代码中调整：

```python
# Token 控制
MAX_TOKENS=2000           # 单次响应最大 token
MAX_CONTEXT_LENGTH=8000   # 上下文窗口大小

# RAG 参数
CHUNK_SIZE=500            # 代码块大小
CHUNK_OVERLAP=50          # 代码块重叠

# Agent 参数
MAX_ITERATIONS=10         # 最大迭代次数
```

---

## 🐛 常见问题

### Q1: 没有输出结果

**排查步骤:**
1. 检查 `mini_deepaudit.log` 日志文件
2. 单独运行 `--agent recon` 确认基础功能
3. 验证 `.env` 中的 API 配置是否正确
4. 确认目标项目包含支持的代码文件

### Q2: Token 超限错误

**解决方案:**
- 降低 `MAX_TOKENS` 参数
- 减小 `CHUNK_SIZE`
- 使用更大上下文窗口的模型

### Q3: Windows 中文乱码

已在 `main.py` 中自动处理，如仍有问题请检查：
- 终端编码设置为 UTF-8
- PowerShell 执行: `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8`

### Q4: RAG 索引慢

- 代码文件数量超过 200 时可能较慢
- 可使用 `--no-rag` 跳过 RAG 检索
- 考虑使用更快的 Embedding 模型

---

## 🔮 发展路线

- [ ] 完整支持 `--agent verification` 单独模式
- [ ] `--no-rag` 参数在 full 模式下完全生效
- [ ] 扩展漏洞规则库 (更多框架/语言)
- [ ] 增加基准测试集评估误报/漏报
- [ ] 更细粒度的报告模板 (含修复 diff)
- [ ] 支持自定义规则集导入

---

## 🤝 贡献指南

欢迎提交 Issue 和 Pull Request！

### 开发环境

```bash
# 安装开发依赖
pip install -r requirements.txt

# 运行测试
pytest -q

# 代码格式化
black services/
```

---

## ⚠️ 免责声明

1. 本项目仅供学习研究使用，禁止用于非法用途
2. 使用本工具进行安全测试需获得明确授权
3. 请遵守当地法律法规，对自己的行为负责
4. 本项目基于 [DeepAudit](https://github.com/lintsinghua/DeepAudit) 的思路重构，遵循 MIT 协议

---

## 🙏 致谢

- **[DeepAudit](https://github.com/lintsinghua/DeepAudit)** — 原始项目启发与架构参考
- **LangChain** — Agent 框架支持
- **ChromaDB** — 向量数据库
- **LiteLLM** — 多模型统一接口

---

## 📄 许可证

[MIT License](LICENSE)

---

<div align="center">

**Made with ❤️ for Learning**

</div>

---

## English Version

### 🔍 Mini-DeepAudit

**Lightweight Multi-Agent Code Security Audit Tool**

A simplified, readable, and debuggable AI audit learning platform based on [DeepAudit](https://github.com/lintsinghua/DeepAudit).

### Key Features

- **Multi-Agent Orchestration** — Orchestrator/Recon/Analysis/DataflowVerifier collaboration
- **RAG Enhanced** — ChromaDB vectorized code retrieval
- **Static Analysis** — Support for Python/Java/JavaScript/Go
- **Debug Friendly** — Per-stage execution with detailed logging
- **Flexible LLM Support** — OpenAI/Claude/DeepSeek/Local models

### Quick Start

```bash
# Install
pip install -r requirements.txt

# Configure
cp .env.example .env
# Edit .env with your API keys

# Run
python main.py --target "./project" --output "report.md"
```

### Comparison with Original

| Feature | DeepAudit | Mini-DeepAudit |
|:---|:---|:---|
| **Scope** | Enterprise Platform | Learning Version |
| **UI** | Web Interface | CLI Only |
| **Verification** | Docker Sandbox | Static Analysis |
| **Setup** | Docker Stack | Local Python |
| **Best For** | Production | Learning/Dev |

### Disclaimer

This project is for educational purposes only. Obtain proper authorization before security testing.

Based on ideas from [DeepAudit](https://github.com/lintsinghua/DeepAudit) — MIT License
