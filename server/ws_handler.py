"""
WebSocket 聊天处理器
管理会话和实时推送 Agent 推理步骤。
集成持久化记忆系统。
"""

import json
import traceback
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from agent.llm_client import LLMClient
from agent.react_agent import ReActAgent
from agent.memory_manager import SessionStore
from tools.base import create_default_registry

router = APIRouter()

# 全局 LLM 和工具注册中心（惰性初始化）
_llm_client = None
_registry = None
_session_store = SessionStore()


def get_llm_client():
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient()
    return _llm_client


def get_registry():
    global _registry
    if _registry is None:
        _registry = create_default_registry()
    return _registry


# 活跃连接的会话映射（WebSocket -> session_data）
# session_data 包含 in-memory 的 history 和 summary
active_sessions: dict[str, dict] = {}


def get_or_create_session(session_id: str = None, user_id: str = "U10001") -> dict:
    """获取或创建持久化会话"""
    if session_id:
        # 先检查内存缓存
        if session_id in active_sessions:
            return active_sessions[session_id]

        # 从数据库加载
        session = _session_store.load_session(session_id)
        if session:
            active_sessions[session_id] = session
            return session

    # 创建新会话
    session = _session_store.create_session(user_id, session_id)
    active_sessions[session["id"]] = session
    return session


@router.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    """WebSocket 聊天端点"""
    await websocket.accept()

    session = None

    try:
        while True:
            # 接收消息
            data = await websocket.receive_text()
            msg = json.loads(data)

            msg_type = msg.get("type", "message")
            content = msg.get("content", "")
            session_id = msg.get("session_id")
            user_id = msg.get("user_id", "U10001")

            if msg_type == "init":
                # 初始化/恢复会话
                session = get_or_create_session(session_id, user_id)
                await websocket.send_json({
                    "type": "session_init",
                    "session_id": session["id"],
                    "history": session.get("messages", []),
                })
                continue

            if msg_type == "new_session":
                # 创建新会话
                session = get_or_create_session(user_id=user_id)
                await websocket.send_json({
                    "type": "session_init",
                    "session_id": session["id"],
                    "history": [],
                })
                continue

            if msg_type == "list_sessions":
                # 列出用户历史会话
                sessions_list = _session_store.list_sessions(user_id=user_id)
                await websocket.send_json({
                    "type": "sessions_list",
                    "sessions": sessions_list,
                })
                continue

            if msg_type == "load_session":
                # 加载指定历史会话
                target_id = msg.get("target_session_id", session_id)
                session = get_or_create_session(target_id, user_id)
                await websocket.send_json({
                    "type": "session_init",
                    "session_id": session["id"],
                    "history": session.get("messages", []),
                })
                continue

            if msg_type == "delete_session":
                # 删除历史会话
                target_id = msg.get("target_session_id", session_id)
                _session_store.delete_session(target_id)
                if target_id in active_sessions:
                    del active_sessions[target_id]
                await websocket.send_json({
                    "type": "session_deleted",
                    "session_id": target_id,
                })
                continue

            if msg_type != "message" or not content.strip():
                continue

            # 确保有会话
            if session is None:
                session = get_or_create_session(session_id, user_id)

            # 记录用户消息（持久化）
            _session_store.save_message(session["id"], "user", content)
            session.setdefault("messages", []).append({
                "role": "user",
                "content": content,
            })

            # 更新会话标题（第一条用户消息）
            if len([m for m in session.get("messages", []) if m.get("role") == "user"]) == 1:
                title = content[:30] + ("..." if len(content) > 30 else "")
                _session_store.update_session_title(session["id"], title)
                session["title"] = title

            # 创建 Agent 并流式处理
            try:
                agent = ReActAgent(
                    llm_client=get_llm_client(),
                    registry=get_registry(),
                    user_id=user_id,
                )

                # 发送 "开始思考" 信号
                await websocket.send_json({"type": "thinking_start"})

                # 使用流式推理（传入 history 和 summary）
                steps = []
                final_answer = ""
                meta_data = None

                for step in agent.chat_stream(
                    content,
                    history=session.get("history", []),
                    session_summary=session.get("summary"),
                ):
                    step_type = step["type"]

                    if step_type == "meta":
                        # 元数据：更新 history 和 summary
                        meta_data = step
                        continue

                    if step_type == "context_compact":
                        # 上下文压缩事件：推送到前端
                        await websocket.send_json({
                            "type": "context_compact",
                            "stats": step.get("stats", {}),
                        })
                        continue

                    step_content = step["content"]
                    steps.append(step)

                    await websocket.send_json({
                        "type": f"step_{step_type}",
                        "content": step_content,
                    })

                    if step_type == "answer":
                        final_answer = step_content

                # 更新会话历史（从 meta 获取）
                if meta_data:
                    session["history"] = meta_data.get("history", [])
                    if meta_data.get("summary"):
                        session["summary"] = meta_data["summary"]
                        _session_store.update_session_summary(
                            session["id"], meta_data["summary"]
                        )
                    # 记录压缩统计（如果有）
                    if meta_data.get("compression_stats"):
                        print(
                            f"📊 会话 {session['id']} 压缩统计: "
                            f"{meta_data['compression_stats']}"
                        )
                else:
                    # fallback: 手动更新历史
                    session.setdefault("history", []).append(
                        {"role": "user", "content": content}
                    )
                    session["history"].append(
                        {"role": "assistant", "content": final_answer}
                    )

                # 保存助手消息（持久化）
                _session_store.save_message(
                    session["id"], "assistant", final_answer,
                    metadata={"steps": steps}
                )
                session.setdefault("messages", []).append({
                    "role": "assistant",
                    "content": final_answer,
                    "steps": steps,
                })

                # 发送完成信号
                await websocket.send_json({
                    "type": "done",
                    "answer": final_answer,
                })

            except Exception as e:
                error_msg = f"Agent 处理出错: {str(e)}"
                traceback.print_exc()
                await websocket.send_json({
                    "type": "error",
                    "content": error_msg,
                })

    except WebSocketDisconnect:
        print(f"WebSocket 断开: session={session['id'] if session else 'none'}")
    except Exception as e:
        traceback.print_exc()
