"""
订单查询 & 物流详情工具
基于 SQLite 的真实实现。
"""

import json
from tools.base import BaseTool, get_db_connection


class GetOrderSummaryTool(BaseTool):
    """查询订单概要信息"""

    name = "get_order_summary"
    description = "根据用户ID和可选的订单号查询订单概要信息，包括订单状态、商品名、价格等。"
    parameters = {
        "user_id": {
            "type": "string",
            "description": "用户ID（如 U10001）",
            "required": True,
        },
        "order_id": {
            "type": "string",
            "description": "订单号（可选，如不提供则返回该用户最近的订单）",
            "required": False,
        },
    }

    def execute(self, user_id: str = None, order_id: str = None, **kwargs) -> str:
        if not user_id:
            return self._error("缺少必填参数: user_id")

        conn = get_db_connection()
        try:
            cursor = conn.cursor()

            if order_id:
                # 按订单号精确查询
                cursor.execute(
                    "SELECT * FROM orders WHERE id = ? AND user_id = ?",
                    (order_id, user_id)
                )
                row = cursor.fetchone()
                if not row:
                    # 尝试只按订单号查
                    cursor.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
                    row = cursor.fetchone()
                    if not row:
                        return self._error(f"未找到订单: {order_id}")
            else:
                # 查询用户最近订单
                cursor.execute(
                    "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC LIMIT 1",
                    (user_id,)
                )
                row = cursor.fetchone()
                if not row:
                    return self._error(f"用户 {user_id} 暂无订单记录")

            result = {
                "order_id": row["id"],
                "user_id": row["user_id"],
                "product_name": row["product_name"],
                "status": row["status"],
                "price": row["price"],
                "quantity": row["quantity"],
                "address": row["address"],
                "created_at": row["created_at"],
                "shipped_at": row["shipped_at"],
                "delivered_at": row["delivered_at"],
            }
            return self._ok(result)
        finally:
            conn.close()


class GetTrackingDetailTool(BaseTool):
    """查询物流跟踪详情"""

    name = "get_tracking_detail"
    description = "根据订单号查询实时物流跟踪信息，返回物流节点时间线。"
    parameters = {
        "order_id": {
            "type": "string",
            "description": "订单号（如 OD100005）",
            "required": True,
        },
    }

    def execute(self, order_id: str = None, **kwargs) -> str:
        if not order_id:
            return self._error("缺少必填参数: order_id")

        conn = get_db_connection()
        try:
            cursor = conn.cursor()

            # 先确认订单存在
            cursor.execute("SELECT status FROM orders WHERE id = ?", (order_id,))
            order = cursor.fetchone()
            if not order:
                return self._error(f"未找到订单: {order_id}")

            if order["status"] == "UNSHIPPED":
                return self._ok({"order_id": order_id, "status": "UNSHIPPED", "msg": "订单尚未发货，暂无物流信息"})

            # 查询物流节点
            cursor.execute(
                "SELECT location, status, update_time FROM tracking WHERE order_id = ? ORDER BY update_time ASC",
                (order_id,)
            )
            nodes = [dict(row) for row in cursor.fetchall()]

            if not nodes:
                return self._ok({
                    "order_id": order_id,
                    "status": order["status"],
                    "msg": "暂无详细物流节点",
                    "tracking": []
                })

            latest = nodes[-1]
            result = {
                "order_id": order_id,
                "order_status": order["status"],
                "current_location": latest["location"],
                "current_status": latest["status"],
                "last_update": latest["update_time"],
                "tracking_nodes": nodes,
            }
            return self._ok(result)
        finally:
            conn.close()
