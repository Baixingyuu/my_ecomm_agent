# 电商客服 Agent — my_ecomm_agent

基于 ReAct 推理框架的电商智能客服系统，支持多轮工具调用、真实数据库查询、智能上下文压缩和实时 Web 聊天界面。

## ✨ 特性

- **ReAct 推理引擎**：Thought → Action → Observation 多轮推理循环。
- **智能上下文压缩 (Claude Code 风格)**：
    - **Token 感知**：基于 Token 用量百分比自动触发压缩，防止上下文溢出。
    - **多级压缩策略**：支持 Soft/Medium/Hard 三级压缩，动态调整保留内容。
    - **工具调用摘要**：智能提取 Action 和 Observation 的关键结果，保留核心逻辑。
    - **自定义压缩指令**：支持针对特定任务的差异化压缩建议。
- **6 个真实工具**：订单查询、物流跟踪、售后处理、知识库检索、地址修改、转人工 — 全部基于 SQLite 实现。
- **可视化前端**：暗色主题 Web 聊天界面，实时展示 Agent 思考过程。
- **LLM 可插拔**：支持云端模型调用和本地**微调后的模型**切换。
- **微调模块**：SFT + DPO 训练脚本，独立管理，打造专属电商语言模型。

## 🚀 快速开始

```bash
# 1. 克隆项目并进入目录
git clone https://github.com/Baixingyuu/my_ecomm_agent.git
cd my_ecomm_agent

# 2. 创建并激活虚拟环境
python3 -m venv .venv
source .venv/bin/activate

# 3. 安装依赖
pip install -r requirements.txt

# 4. 启动服务
python -m server.app

# 5. 打开浏览器访问 http://localhost:8900
```

## 📁 项目结构

```
my_ecomm_agent/
├── agent/           # Agent 核心（LLM 客户端、ReAct 循环、Prompt 模板、上下文压缩）
├── tools/           # 真实工具实现（基于 SQLite）
├── server/          # FastAPI 服务 + WebSocket + 前端 UI
├── finetuning/      # 微调模块（SFT、DPO、模型合并）
├── data/            # 数据库种子数据 + 训练数据
├── evaluation/      # 评估文档
└── tests/           # 测试套件（包含 Token 估算与压缩测试）
```

## 🔧 配置

编辑 `.env` 文件：

| 变量 | 说明 | 示例值 |
|------|------|--------|
| `LLM_BACKEND` | LLM 模式 (api/local) | `api` |
| `API_BASE_URL` | 云端模型 API 地址 | `https://api.example.com/v1` |
| `API_KEY` | API 密钥 | `sk-xxxx` |
| `API_MODEL` | 模型名 | `fine-tuned-model-v1` |
| `LOCAL_MODEL_PATH` | 本地微调模型路径 | `/path/to/your/model` |
| `SERVER_PORT` | 服务端口 | `8900` |

## 🧪 测试

项目包含完整的单元测试与集成测试，涵盖工具解析、ReAct 逻辑以及最新的上下文压缩机制。

```bash
python -m pytest tests/ -v
```

## 📝 License

MIT
