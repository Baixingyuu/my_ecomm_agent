"""
工具单元测试
测试所有工具的 SQLite 查询逻辑和参数校验。
"""

import os
import sys
import json
import pytest
import sqlite3
import tempfile
from unittest.mock import patch

# Add project root to path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from data.seed_data import init_database


@pytest.fixture(scope="session")
def db_path():
    """创建临时测试数据库（session 级别，所有测试共用）"""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    # 删除空文件以触发 init
    os.unlink(path)
    init_database(path)
    yield path
    os.unlink(path)


def _make_conn(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


@pytest.fixture(autouse=True)
def patch_db(db_path):
    """让所有工具使用测试数据库"""
    with patch("tools.base.get_db_connection", lambda db_path=None: _make_conn(db_path or os.environ.get("DATABASE_PATH", ""))):
        os.environ["DATABASE_PATH"] = db_path
        yield


class TestGetOrderSummary:
    def test_query_by_user_id(self):
        from tools.order_tools import GetOrderSummaryTool
        tool = GetOrderSummaryTool()
        result = json.loads(tool.execute(user_id="U10001"))
        assert "order_id" in result
        assert result["user_id"] == "U10001"

    def test_query_by_order_id(self):
        from tools.order_tools import GetOrderSummaryTool
        tool = GetOrderSummaryTool()
        result = json.loads(tool.execute(user_id="U10001", order_id="OD100001"))
        assert result["order_id"] == "OD100001"
        assert result["status"] == "UNSHIPPED"
        assert result["product_name"] == "KT9篮球鞋"

    def test_order_not_found(self):
        from tools.order_tools import GetOrderSummaryTool
        tool = GetOrderSummaryTool()
        result = json.loads(tool.execute(user_id="U10001", order_id="FAKE_ORDER"))
        assert result.get("status") == "error" or "未找到" in result.get("msg", "")

    def test_missing_user_id(self):
        from tools.order_tools import GetOrderSummaryTool
        tool = GetOrderSummaryTool()
        result = json.loads(tool.execute())
        assert result.get("status") == "error" or "缺少" in result.get("msg", "")


class TestGetTrackingDetail:
    def test_tracking_with_nodes(self):
        from tools.order_tools import GetTrackingDetailTool
        tool = GetTrackingDetailTool()
        result = json.loads(tool.execute(order_id="OD100005"))
        assert "tracking_nodes" in result
        assert len(result["tracking_nodes"]) > 0
        assert result["order_status"] == "TRANSIT"

    def test_unshipped_order(self):
        from tools.order_tools import GetTrackingDetailTool
        tool = GetTrackingDetailTool()
        result = json.loads(tool.execute(order_id="OD100001"))
        assert result["status"] == "UNSHIPPED"

    def test_missing_order_id(self):
        from tools.order_tools import GetTrackingDetailTool
        tool = GetTrackingDetailTool()
        result = json.loads(tool.execute())
        assert result.get("status") == "error" or "缺少" in result.get("msg", "")


class TestExecuteAfterSalesAction:
    def test_cancel_unshipped(self):
        from tools.aftersales_tools import ExecuteAfterSalesActionTool
        tool = ExecuteAfterSalesActionTool()
        result = json.loads(tool.execute(
            order_id="OD100001", action_type="CANCEL_ORDER_REFUND", reason="不想要了"
        ))
        assert result["status"] == "success"

    def test_invalid_action_for_status(self):
        from tools.aftersales_tools import ExecuteAfterSalesActionTool
        tool = ExecuteAfterSalesActionTool()
        # UNSHIPPED 订单不能 RETURN_AND_REFUND
        result = json.loads(tool.execute(
            order_id="OD100002", action_type="RETURN_AND_REFUND"
        ))
        assert result.get("status") == "error" or "不支持" in result.get("msg", "")

    def test_closed_order(self):
        from tools.aftersales_tools import ExecuteAfterSalesActionTool
        tool = ExecuteAfterSalesActionTool()
        result = json.loads(tool.execute(
            order_id="OD100018", action_type="CANCEL_ORDER_REFUND"
        ))
        assert result.get("status") == "error" or "已关闭" in result.get("msg", "")


class TestQueryKnowledgeBase:
    def test_refund_policy(self):
        from tools.knowledge_tools import QueryKnowledgeBaseTool
        tool = QueryKnowledgeBaseTool()
        result = tool.execute(query="退款政策", cat="refund_policy")
        assert "退款" in result

    def test_promotion(self):
        from tools.knowledge_tools import QueryKnowledgeBaseTool
        tool = QueryKnowledgeBaseTool()
        result = tool.execute(query="优惠活动", cat="promotion")
        assert "活动" in result or "满" in result

    def test_invalid_category(self):
        from tools.knowledge_tools import QueryKnowledgeBaseTool
        tool = QueryKnowledgeBaseTool()
        result = json.loads(tool.execute(query="test", cat="invalid_cat"))
        assert result.get("status") == "error" or "无效" in result.get("msg", "")


class TestExecuteUpdateAddress:
    def test_update_unshipped(self):
        from tools.address_tools import ExecuteUpdateAddressTool
        tool = ExecuteUpdateAddressTool()
        result = json.loads(tool.execute(
            order_id="OD100002", new_address="上海市徐汇区漕溪北路999号"
        ))
        assert result["status"] == "success"

    def test_update_delivered_rejected(self):
        from tools.address_tools import ExecuteUpdateAddressTool
        tool = ExecuteUpdateAddressTool()
        result = json.loads(tool.execute(
            order_id="OD100010", new_address="北京市海淀区中关村"
        ))
        assert result.get("status") == "error" or "无法" in result.get("msg", "")

    def test_restricted_region(self):
        from tools.address_tools import ExecuteUpdateAddressTool
        tool = ExecuteUpdateAddressTool()
        result = json.loads(tool.execute(
            order_id="OD100003", new_address="西藏自治区拉萨市城关区"
        ))
        assert result["status"] == "fail"


class TestSystemTransferHuman:
    def test_transfer(self):
        from tools.transfer_tools import SystemTransferHumanTool
        tool = SystemTransferHumanTool()
        result = json.loads(tool.execute(
            user_id="U10001",
            reason="用户投诉订单OD100001发货太慢，情绪激烈",
            priority="high"
        ))
        assert result["status"] in ("connected", "queued", "off_duty")

    def test_missing_reason(self):
        from tools.transfer_tools import SystemTransferHumanTool
        tool = SystemTransferHumanTool()
        result = json.loads(tool.execute(user_id="U10001"))
        assert result.get("status") == "error" or "缺少" in result.get("msg", "")
