"""
地址修改工具
根据订单状态决定是否允许修改地址。
"""

import json
from tools.base import BaseTool, get_db_connection


class ExecuteUpdateAddressTool(BaseTool):
    """修改收货地址"""

    name = "execute_update_address"
    description = "修改订单的收货地址。仅未发货和运输中的订单可以修改。已送达/已签收/已关闭的订单无法修改地址。"
    parameters = {
        "order_id": {
            "type": "string",
            "description": "订单号",
            "required": True,
        },
        "new_address": {
            "type": "string",
            "description": "新的收货地址（必须是完整地址）",
            "required": True,
        },
    }

    # 不支持配送的地区关键词
    RESTRICTED_REGIONS = ["西藏", "新疆偏远"]

    def execute(self, order_id: str = None, new_address: str = None, **kwargs) -> str:
        if not order_id:
            return self._error("缺少必填参数: order_id")
        if not new_address:
            return self._error("缺少必填参数: new_address")

        conn = get_db_connection()
        try:
            cursor = conn.cursor()

            # 查询订单
            cursor.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
            order = cursor.fetchone()
            if not order:
                return self._error(f"未找到订单: {order_id}")

            status = order["status"]
            old_address = order["address"]

            # 状态校验
            if status in ("DELIVERED", "RECEIVED"):
                return self._error(
                    f"订单 {order_id} 已{('送达' if status == 'DELIVERED' else '签收')}，"
                    f"无法修改地址。如需帮助请联系人工客服。"
                )
            if status == "CLOSED":
                return self._error(f"订单 {order_id} 已关闭，无法修改地址。")

            # 检查限制地区
            for region in self.RESTRICTED_REGIONS:
                if region in new_address:
                    return self._ok({
                        "status": "fail",
                        "msg": f"该地区（{region}）暂不支持修改配送，可能涉及额外运费。请联系人工客服核实。",
                    })

            # 执行地址修改
            cursor.execute(
                "UPDATE orders SET address = ? WHERE id = ?",
                (new_address, order_id)
            )
            conn.commit()

            result = {
                "status": "success",
                "order_id": order_id,
                "old_address": old_address,
                "new_address": new_address,
            }

            # TRANSIT 状态额外提示
            if status == "TRANSIT":
                result["warning"] = "由于订单已在运输中，修改地址可能产生转寄费用或物流延迟1-2天。"
            else:
                result["msg"] = "地址修改成功！"

            return self._ok(result)
        finally:
            conn.close()
