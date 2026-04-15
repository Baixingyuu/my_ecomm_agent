"""
售后执行工具
支持退款、换货、物流拦截等售后操作。
"""

import json
from datetime import datetime
from tools.base import BaseTool, get_db_connection


class ExecuteAfterSalesActionTool(BaseTool):
    """执行售后操作"""

    name = "execute_aftersales_action"
    description = "执行售后操作（退款、换货、物流拦截等）。根据订单状态自动执行对应的售后流程。"
    parameters = {
        "order_id": {
            "type": "string",
            "description": "订单号",
            "required": True,
        },
        "action_type": {
            "type": "string",
            "description": "售后类型: CANCEL_ORDER_REFUND(取消退款) / INTERCEPT_LOGISTICS(物流拦截) / RETURN_AND_REFUND(退货退款) / EXCHANGE_GOODS(换货)",
            "required": True,
        },
        "reason": {
            "type": "string",
            "description": "售后原因说明",
            "required": False,
        },
        "amount": {
            "type": "number",
            "description": "退款金额（可选，默认全额）",
            "required": False,
        },
    }

    VALID_ACTIONS = {
        "CANCEL_ORDER_REFUND",
        "INTERCEPT_LOGISTICS",
        "RETURN_AND_REFUND",
        "EXCHANGE_GOODS",
    }

    # 各状态允许的售后操作
    STATUS_ACTION_MAP = {
        "UNSHIPPED": {"CANCEL_ORDER_REFUND"},
        "TRANSIT": {"INTERCEPT_LOGISTICS", "RETURN_AND_REFUND"},
        "DELIVERED": {"RETURN_AND_REFUND", "EXCHANGE_GOODS"},
        "RECEIVED": {"RETURN_AND_REFUND", "EXCHANGE_GOODS"},
        "CLOSED": set(),
    }

    def execute(self, order_id: str = None, action_type: str = None,
                reason: str = None, amount: float = None, **kwargs) -> str:
        if not order_id:
            return self._error("缺少必填参数: order_id")
        if not action_type:
            return self._error("缺少必填参数: action_type")
        if action_type not in self.VALID_ACTIONS:
            return self._error(f"无效的售后类型: {action_type}。有效值为: {', '.join(self.VALID_ACTIONS)}")

        conn = get_db_connection()
        try:
            cursor = conn.cursor()

            # 查询订单状态
            cursor.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
            order = cursor.fetchone()
            if not order:
                return self._error(f"未找到订单: {order_id}")

            status = order["status"]

            # 检查状态是否允许操作
            allowed = self.STATUS_ACTION_MAP.get(status, set())
            if action_type not in allowed:
                if status == "CLOSED":
                    return self._error(f"订单 {order_id} 已关闭，无法执行售后操作")
                return self._error(
                    f"订单当前状态为 {status}，不支持 {action_type} 操作。"
                    f"当前状态允许的操作: {', '.join(allowed) if allowed else '无'}"
                )

            # 创建售后记录
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cursor.execute(
                "INSERT INTO aftersales (order_id, user_id, action_type, status, reason, created_at) "
                "VALUES (?, ?, ?, 'PROCESSING', ?, ?)",
                (order_id, order["user_id"], action_type, reason or "", now)
            )

            # 构建返回消息
            refund_amount = amount or order["price"] * order["quantity"]
            action_msgs = {
                "CANCEL_ORDER_REFUND": f"已成功提交取消订单并退款申请，预计退款金额 ¥{refund_amount}，将在10分钟内退回原支付方式。",
                "INTERCEPT_LOGISTICS": f"已发起物流拦截请求，拦截结果将在2-4小时内通知您。若拦截成功将自动退款 ¥{refund_amount}。",
                "RETURN_AND_REFUND": f"退货退款申请已提交，请将商品寄回至：浙江嘉兴仓库（具体地址稍后短信通知）。收到退货后3-5个工作日退款 ¥{refund_amount}。",
                "EXCHANGE_GOODS": f"换货申请已提交，请将商品寄回。收到后我们会尽快为您发出新商品。",
            }

            conn.commit()

            return self._ok({
                "status": "success",
                "order_id": order_id,
                "action_type": action_type,
                "msg": action_msgs[action_type],
            })
        finally:
            conn.close()
