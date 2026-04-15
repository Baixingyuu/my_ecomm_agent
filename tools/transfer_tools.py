"""
转人工客服工具
查询坐席在班状态，返回人工客服接入结果。
"""

import json
from datetime import datetime
from tools.base import BaseTool, get_db_connection


class SystemTransferHumanTool(BaseTool):
    """转接人工客服"""

    name = "system_transfer_human"
    description = "将会话转接给人工客服。会检查当前是否在人工客服工作时间，并分配空闲坐席。"
    parameters = {
        "user_id": {
            "type": "string",
            "description": "用户ID",
            "required": True,
        },
        "reason": {
            "type": "string",
            "description": "转人工原因（需要LLM总结的结构化摘要，不能只写'转人工'）",
            "required": True,
        },
        "priority": {
            "type": "string",
            "description": "优先级: normal(普通) / high(紧急) / urgent(投诉/情绪激烈)",
            "required": False,
        },
    }

    def execute(self, user_id: str = None, reason: str = None,
                priority: str = "normal", **kwargs) -> str:
        if not user_id:
            return self._error("缺少必填参数: user_id")
        if not reason:
            return self._error("缺少必填参数: reason")

        conn = get_db_connection()
        try:
            cursor = conn.cursor()

            # 查询当前时间的在班客服
            now = datetime.now()
            current_time = now.strftime("%H:%M")

            # 查询在工作时间内且状态为 ONLINE 的客服
            cursor.execute(
                """SELECT * FROM human_agents
                   WHERE status = 'ONLINE'
                   AND work_start <= ? AND work_end > ?
                   ORDER BY RANDOM() LIMIT 1""",
                (current_time, current_time)
            )
            agent = cursor.fetchone()

            if agent:
                # 将该客服标记为 BUSY
                cursor.execute(
                    "UPDATE human_agents SET status = 'BUSY' WHERE id = ?",
                    (agent["id"],)
                )
                conn.commit()

                return self._ok({
                    "status": "connected",
                    "agent_id": agent["id"],
                    "agent_name": agent["name"],
                    "msg": f"人工客服 {agent['name']} 已接入，正在为您服务。",
                    "transfer_reason": reason,
                    "priority": priority,
                })
            else:
                # 检查是否在工作时间
                cursor.execute(
                    """SELECT * FROM human_agents
                       WHERE work_start <= ? AND work_end > ?""",
                    (current_time, current_time)
                )
                any_on_duty = cursor.fetchone()

                if any_on_duty:
                    # 有客服在班但都忙
                    return self._ok({
                        "status": "queued",
                        "msg": "当前人工客服全部繁忙，您的请求已加入排队。预计等待时间约5-10分钟。",
                        "queue_position": 3,
                        "transfer_reason": reason,
                    })
                else:
                    # 非工作时间
                    return self._ok({
                        "status": "off_duty",
                        "msg": "当前非人工客服工作时间（09:00-22:00）。您的问题已记录，我们会在次日优先处理。您也可以留言说明具体问题。",
                        "work_hours": "09:00-22:00",
                        "transfer_reason": reason,
                    })
        finally:
            conn.close()
