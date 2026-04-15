"""
API 端点测试
测试 FastAPI 接口是否正常工作。
"""

import os
import sys
import pytest
from httpx import AsyncClient, ASGITransport

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

# Set test environment
os.environ.setdefault("DATABASE_PATH", os.path.join(PROJECT_ROOT, "data", "ecomm.db"))
os.environ.setdefault("API_KEY", "test-key")
os.environ.setdefault("LLM_BACKEND", "api")

from server.app import app


@pytest.fixture
def transport():
    return ASGITransport(app=app)


@pytest.mark.asyncio
async def test_health(transport):
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"


@pytest.mark.asyncio
async def test_index_page(transport):
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]


@pytest.mark.asyncio
async def test_list_tools(transport):
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/tools")
        assert response.status_code == 200
        data = response.json()
        assert "tools" in data
        tool_names = [t["name"] for t in data["tools"]]
        assert "get_order_summary" in tool_names
        assert "query_knowledge_base" in tool_names


@pytest.mark.asyncio
async def test_list_sessions(transport):
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/sessions")
        assert response.status_code == 200
        assert "sessions" in response.json()
