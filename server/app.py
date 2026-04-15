"""
FastAPI 主应用
提供 WebSocket 聊天、REST API 和静态文件服务。
"""

import os
import sys
import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

# 确保项目根目录在 Python 路径中
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from dotenv import load_dotenv
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

from server.ws_handler import router as ws_router
from server.api_routes import router as api_router
from data.seed_data import init_database

# 初始化数据库
init_database()

app = FastAPI(
    title="电商客服 Agent",
    description="基于 ReAct 推理的电商智能客服系统",
    version="1.0.0",
)

# 注册路由
app.include_router(ws_router)
app.include_router(api_router, prefix="/api")

# 静态文件
static_dir = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.get("/")
async def index():
    """返回聊天页面"""
    return FileResponse(os.path.join(static_dir, "index.html"))


@app.get("/health")
async def health():
    """健康检查"""
    return {"status": "ok", "service": "ecomm-agent"}


def main():
    host = os.environ.get("SERVER_HOST", "0.0.0.0")
    port = int(os.environ.get("SERVER_PORT", "8000"))
    print(f"\n🚀 电商客服 Agent 启动中...")
    print(f"   地址: http://{host}:{port}")
    print(f"   聊天页面: http://{host}:{port}/")
    print(f"   API 文档: http://{host}:{port}/docs\n")
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
