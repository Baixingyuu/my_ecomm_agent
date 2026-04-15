"""
REST API 路由
提供会话管理、工具查询、用户画像等接口。
"""

from fastapi import APIRouter
from pydantic import BaseModel
from tools.base import create_default_registry
from agent.memory_manager import SessionStore, UserProfileManager

router = APIRouter()

_session_store = SessionStore()
_profile_mgr = UserProfileManager()


class ChatRequest(BaseModel):
    message: str
    session_id: str = None
    user_id: str = "U10001"


class ProfileUpdateRequest(BaseModel):
    """用户画像手动更新请求"""
    shoe_size: str = None
    clothing_size: str = None
    preferred_brands: list[str] = None
    price_range: str = None
    style_preferences: list[str] = None
    skin_type: str = None
    allergies: list[str] = None
    address_preference: str = None
    notes: list[str] = None


# ===== 会话管理 =====

@router.get("/sessions")
async def list_sessions(user_id: str = None):
    """列出所有持久化会话"""
    sessions = _session_store.list_sessions(user_id=user_id)
    return {"sessions": sessions}


@router.get("/sessions/{session_id}")
async def get_session(session_id: str):
    """获取会话详情（含完整消息历史）"""
    session = _session_store.load_session(session_id)
    if not session:
        return {"error": "会话不存在"}
    return {
        "id": session["id"],
        "user_id": session["user_id"],
        "title": session["title"],
        "created_at": session["created_at"],
        "updated_at": session["updated_at"],
        "messages": session["messages"],
        "summary": session.get("summary"),
    }


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    """删除会话"""
    _session_store.delete_session(session_id)
    return {"status": "ok"}


# ===== 用户画像 =====

@router.get("/profile/{user_id}")
async def get_profile(user_id: str):
    """查询用户画像"""
    profile = _profile_mgr.get_profile(user_id)
    summary = _profile_mgr.get_profile_summary(user_id)
    return {
        "user_id": user_id,
        "profile": profile,
        "summary": summary,
    }


@router.put("/profile/{user_id}")
async def update_profile(user_id: str, req: ProfileUpdateRequest):
    """手动更新用户画像"""
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    if not updates:
        return {"error": "没有提供任何更新字段"}

    _profile_mgr.update_profile(user_id, updates)
    profile = _profile_mgr.get_profile(user_id)
    return {
        "status": "ok",
        "user_id": user_id,
        "profile": profile,
    }


# ===== 工具管理 =====

@router.get("/tools")
async def list_tools():
    """列出所有可用工具"""
    registry = create_default_registry()
    tools = []
    for name in registry.list_tools():
        tool = registry.get_tool(name)
        tools.append(tool.get_spec())
    return {"tools": tools}
