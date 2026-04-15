"""
工具基类 & 注册中心
提供统一的工具接口和自动注册机制。
"""

import sqlite3
import os
import json
from abc import ABC, abstractmethod
from typing import Any


def get_db_connection(db_path: str = None) -> sqlite3.Connection:
    """获取数据库连接"""
    if db_path is None:
        from dotenv import load_dotenv
        load_dotenv()
        db_path = os.environ.get("DATABASE_PATH", "data/ecomm.db")
        if not os.path.isabs(db_path):
            project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            db_path = os.path.join(project_root, db_path)

    if not os.path.exists(db_path):
        # 自动初始化数据库
        from data.seed_data import init_database
        init_database(db_path)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


class BaseTool(ABC):
    """工具基类"""

    name: str = ""
    description: str = ""
    parameters: dict = {}

    @abstractmethod
    def execute(self, **kwargs) -> str:
        """
        执行工具逻辑，返回 JSON 字符串结果。
        所有工具必须实现此方法。
        """
        raise NotImplementedError

    def get_spec(self) -> dict:
        """返回工具规格描述（用于 Prompt 注入）"""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
        }

    def _ok(self, data: Any) -> str:
        """返回成功结果"""
        if isinstance(data, str):
            return data
        return json.dumps(data, ensure_ascii=False)

    def _error(self, msg: str) -> str:
        """返回错误结果"""
        return json.dumps({"status": "error", "msg": msg}, ensure_ascii=False)


class ToolRegistry:
    """工具注册中心 — 单例模式"""

    _instance = None
    _tools: dict[str, BaseTool] = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._tools = {}
        return cls._instance

    def register(self, tool: BaseTool):
        """注册一个工具"""
        self._tools[tool.name] = tool

    def get_tool(self, name: str) -> BaseTool | None:
        """按名称获取工具"""
        return self._tools.get(name)

    def execute(self, name: str, params: dict) -> str:
        """按名称执行工具"""
        tool = self.get_tool(name)
        if tool is None:
            return json.dumps({"status": "error", "msg": f"未知工具: {name}"}, ensure_ascii=False)
        try:
            return tool.execute(**params)
        except Exception as e:
            return json.dumps({"status": "error", "msg": f"工具执行失败: {str(e)}"}, ensure_ascii=False)

    def list_tools(self) -> list[str]:
        """列出所有已注册工具名"""
        return list(self._tools.keys())

    def get_tool_descriptions(self) -> str:
        """生成所有工具的文本描述，用于注入 System Prompt"""
        lines = []
        for tool in self._tools.values():
            params_desc = []
            for p_name, p_info in tool.parameters.items():
                required = "(必填)" if p_info.get("required", False) else "(可选)"
                params_desc.append(f'    - {p_name}{required}: {p_info.get("description", "")}')
            params_str = "\n".join(params_desc)
            lines.append(f"- {tool.name}: {tool.description}\n  参数:\n{params_str}")
        return "\n\n".join(lines)


def create_default_registry() -> ToolRegistry:
    """创建并返回包含所有默认工具的注册中心"""
    from tools.order_tools import GetOrderSummaryTool, GetTrackingDetailTool
    from tools.aftersales_tools import ExecuteAfterSalesActionTool
    from tools.knowledge_tools import QueryKnowledgeBaseTool
    from tools.address_tools import ExecuteUpdateAddressTool
    from tools.transfer_tools import SystemTransferHumanTool
    from tools.recommend_tools import RecommendProductTool

    registry = ToolRegistry()
    registry.register(GetOrderSummaryTool())
    registry.register(GetTrackingDetailTool())
    registry.register(ExecuteAfterSalesActionTool())
    registry.register(QueryKnowledgeBaseTool())
    registry.register(ExecuteUpdateAddressTool())
    registry.register(SystemTransferHumanTool())
    registry.register(RecommendProductTool())
    return registry
