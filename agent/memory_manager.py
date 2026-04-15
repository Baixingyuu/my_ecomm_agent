"""
记忆管理器 — 类 Claude Code 风格的三层记忆系统
1. SessionStore: 会话持久化（SQLite）
2. ContextCompressor: 上下文压缩（LLM 摘要）
3. UserProfileManager: 用户画像持久化（自动提取偏好）
"""

import json
import uuid
import os
import re
from datetime import datetime
from typing import Optional


def _get_db():
    """延迟导入避免循环依赖"""
    from tools.base import get_db_connection
    return get_db_connection()


# ==================== 会话持久化 ====================

class SessionStore:
    """会话持久化存储 — 基于 SQLite"""

    def create_session(self, user_id: str, session_id: str = None) -> dict:
        """创建新会话"""
        sid = session_id or str(uuid.uuid4())[:8]
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        conn = _get_db()
        try:
            conn.execute(
                "INSERT OR IGNORE INTO chat_sessions (id, user_id, title, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (sid, user_id, "新对话", now, now)
            )
            conn.commit()
        finally:
            conn.close()

        return {"id": sid, "user_id": user_id, "title": "新对话",
                "created_at": now, "updated_at": now, "history": [], "messages": []}

    def save_message(self, session_id: str, role: str, content: str,
                     metadata: dict = None):
        """保存一条消息到数据库"""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        meta_json = json.dumps(metadata, ensure_ascii=False) if metadata else None

        conn = _get_db()
        try:
            conn.execute(
                "INSERT INTO chat_messages (session_id, role, content, timestamp, metadata) "
                "VALUES (?, ?, ?, ?, ?)",
                (session_id, role, content, now, meta_json)
            )
            # 更新会话的 updated_at
            conn.execute(
                "UPDATE chat_sessions SET updated_at = ? WHERE id = ?",
                (now, session_id)
            )
            conn.commit()
        finally:
            conn.close()

    def update_session_title(self, session_id: str, title: str):
        """更新会话标题（取自第一条用户消息）"""
        conn = _get_db()
        try:
            conn.execute(
                "UPDATE chat_sessions SET title = ? WHERE id = ?",
                (title[:50], session_id)
            )
            conn.commit()
        finally:
            conn.close()

    def update_session_summary(self, session_id: str, summary: str):
        """更新会话的压缩摘要"""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = _get_db()
        try:
            conn.execute(
                "UPDATE chat_sessions SET summary = ?, updated_at = ? WHERE id = ?",
                (summary, now, session_id)
            )
            conn.commit()
        finally:
            conn.close()

    def load_session(self, session_id: str) -> Optional[dict]:
        """加载会话及其消息"""
        conn = _get_db()
        try:
            cursor = conn.cursor()

            # 加载会话元数据
            cursor.execute("SELECT * FROM chat_sessions WHERE id = ?", (session_id,))
            session_row = cursor.fetchone()
            if not session_row:
                return None

            # 加载消息
            cursor.execute(
                "SELECT role, content, timestamp, metadata FROM chat_messages "
                "WHERE session_id = ? ORDER BY id ASC",
                (session_id,)
            )
            messages = []
            history = []  # 用于 LLM 的精简历史
            for row in cursor.fetchall():
                meta = json.loads(row["metadata"]) if row["metadata"] else None
                msg = {
                    "role": row["role"],
                    "content": row["content"],
                }
                if meta and "steps" in meta:
                    msg["steps"] = meta["steps"]
                messages.append(msg)

                # history 只保留 user 和 assistant
                if row["role"] in ("user", "assistant"):
                    history.append({"role": row["role"], "content": row["content"]})

            return {
                "id": session_row["id"],
                "user_id": session_row["user_id"],
                "title": session_row["title"],
                "created_at": session_row["created_at"],
                "updated_at": session_row["updated_at"],
                "summary": session_row["summary"],
                "messages": messages,
                "history": history,
            }
        finally:
            conn.close()

    def list_sessions(self, user_id: str = None, limit: int = 50) -> list[dict]:
        """列出会话列表（按最后活动时间排序）"""
        conn = _get_db()
        try:
            cursor = conn.cursor()
            if user_id:
                cursor.execute(
                    "SELECT id, user_id, title, created_at, updated_at FROM chat_sessions "
                    "WHERE user_id = ? AND is_active = 1 "
                    "ORDER BY updated_at DESC LIMIT ?",
                    (user_id, limit)
                )
            else:
                cursor.execute(
                    "SELECT id, user_id, title, created_at, updated_at FROM chat_sessions "
                    "WHERE is_active = 1 "
                    "ORDER BY updated_at DESC LIMIT ?",
                    (limit,)
                )
            return [dict(row) for row in cursor.fetchall()]
        finally:
            conn.close()

    def delete_session(self, session_id: str):
        """软删除会话"""
        conn = _get_db()
        try:
            conn.execute(
                "UPDATE chat_sessions SET is_active = 0 WHERE id = ?",
                (session_id,)
            )
            conn.commit()
        finally:
            conn.close()

    def get_message_count(self, session_id: str) -> int:
        """获取会话消息数"""
        conn = _get_db()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT COUNT(*) as cnt FROM chat_messages WHERE session_id = ?",
                (session_id,)
            )
            row = cursor.fetchone()
            return row["cnt"] if row else 0
        finally:
            conn.close()


# ==================== Token 估算器 ====================

class TokenEstimator:
    """
    轻量级 Token 估算器 — 无需外部 tokenizer 依赖。
    使用 heuristic 规则估算中英文混合文本的 token 数。

    估算规则：
    - 中文字符：约 0.6 token/字（因为大多数中文 tokenizer 1~2 token 一个字）
    - 英文单词：约 1.3 token/word（subword tokenization 平均值）
    - 标点/空格：约 1 token/个
    """

    @staticmethod
    def estimate_tokens(text: str) -> int:
        """估算单段文本的 token 数"""
        if not text:
            return 0

        chinese_chars = 0
        ascii_chars = 0

        for ch in text:
            if '\u4e00' <= ch <= '\u9fff' or '\u3000' <= ch <= '\u303f':
                chinese_chars += 1
            else:
                ascii_chars += 1

        # 中文字符按 0.6 token/字，英文按 ~0.25 token/char（约4字符=1token）
        chinese_tokens = int(chinese_chars * 0.6)
        english_tokens = int(ascii_chars * 0.25)

        return max(chinese_tokens + english_tokens, 1)

    @staticmethod
    def estimate_messages_tokens(messages: list[dict]) -> int:
        """估算消息列表的总 token 数"""
        total = 0
        for msg in messages:
            # 每条消息有固定开销（role 标记等），约 4 tokens
            total += 4
            content = msg.get("content", "")
            total += TokenEstimator.estimate_tokens(content)
        return total


# ==================== 上下文压缩 ====================

class ContextCompressor:
    """
    上下文压缩器 — 类 Claude Code 风格

    核心机制：
    1. 基于 token 用量百分比 + 消息条数双重触发
    2. 三级压缩策略：soft / medium / hard
    3. 工具调用结果专项摘要
    4. 支持自定义 compact 指令（如 "focus on order history"）
    5. 压缩统计追踪
    """

    # 上下文窗口大小（token 数，DeepSeek 模型安全值）
    MAX_CONTEXT_TOKENS = 16000
    # 压缩级别阈值（占窗口百分比）
    SOFT_COMPRESS_RATIO = 0.80    # 80% → 轻度压缩
    HARD_COMPRESS_RATIO = 0.95    # 95% → 紧急压缩
    # 消息条数阈值（向后兼容）
    COMPRESS_THRESHOLD = 20

    # 各级别保留的最近消息数
    KEEP_RECENT_BY_LEVEL = {
        "soft": 8,      # 轻度：保留较多上下文
        "medium": 6,    # 中度：平衡
        "hard": 4,      # 紧急：最小保留
    }

    def __init__(self, llm_client=None, max_context_tokens: int = None):
        self.llm = llm_client
        if max_context_tokens:
            self.MAX_CONTEXT_TOKENS = max_context_tokens
        self.estimator = TokenEstimator()
        # 压缩统计
        self._stats = {
            "compress_count": 0,
            "total_tokens_before": 0,
            "total_tokens_after": 0,
        }

    def get_compression_level(self, history: list[dict]) -> str:
        """
        判断当前压缩级别。

        Returns:
            "none" — 无需压缩
            "soft" — 轻度压缩（80% ≤ 占比 < 95%）
            "medium" — 中度压缩（消息数超过阈值）
            "hard" — 紧急压缩（占比 ≥ 95%）
        """
        token_count = self.estimator.estimate_messages_tokens(history)
        ratio = token_count / self.MAX_CONTEXT_TOKENS
        msg_count = len(history)

        if ratio >= self.HARD_COMPRESS_RATIO:
            return "hard"
        if ratio >= self.SOFT_COMPRESS_RATIO:
            return "soft"
        if msg_count > self.COMPRESS_THRESHOLD:
            return "medium"
        return "none"

    def should_compress(self, history: list[dict]) -> bool:
        """判断是否需要压缩（向后兼容接口）"""
        return self.get_compression_level(history) != "none"

    def compress(self, history: list[dict], existing_summary: str = None,
                 compact_instructions: str = None) -> dict:
        """
        压缩对话历史。

        Args:
            history: 对话历史消息列表
            existing_summary: 上一次压缩的摘要（增量压缩）
            compact_instructions: 自定义压缩指令（如 "focus on order issues"）

        Returns:
            {
                "summary": "压缩后的摘要文本",
                "kept_history": [保留的最近消息列表],
                "level": "soft|medium|hard",
                "stats": {
                    "tokens_before": int,
                    "tokens_after": int,
                    "messages_compressed": int,
                    "messages_kept": int,
                }
            }
        """
        level = self.get_compression_level(history)
        if level == "none":
            return {
                "summary": existing_summary or "",
                "kept_history": history,
                "level": "none",
                "stats": {"tokens_before": 0, "tokens_after": 0,
                          "messages_compressed": 0, "messages_kept": len(history)},
            }

        keep_recent = self.KEEP_RECENT_BY_LEVEL.get(level, 6)
        tokens_before = self.estimator.estimate_messages_tokens(history)

        if not self.llm:
            # 无 LLM 时使用简单截断
            kept = history[-keep_recent:] if len(history) > keep_recent else history
            tokens_after = self.estimator.estimate_messages_tokens(kept)
            stats = {
                "tokens_before": tokens_before,
                "tokens_after": tokens_after,
                "messages_compressed": len(history) - len(kept),
                "messages_kept": len(kept),
            }
            # 更新累计统计
            self._stats["compress_count"] += 1
            self._stats["total_tokens_before"] += tokens_before
            self._stats["total_tokens_after"] += tokens_after
            return {
                "summary": existing_summary or "",
                "kept_history": kept,
                "level": level,
                "stats": stats,
            }

        # 分离：需要压缩的历史 vs 保留的最近消息
        if len(history) > keep_recent:
            to_compress = history[:-keep_recent]
            to_keep = history[-keep_recent:]
        else:
            to_compress = []
            to_keep = history

        if not to_compress:
            return {
                "summary": existing_summary or "",
                "kept_history": to_keep,
                "level": level,
                "stats": {"tokens_before": tokens_before, "tokens_after": tokens_before,
                          "messages_compressed": 0, "messages_kept": len(to_keep)},
            }

        # 格式化对话文本（包含工具调用摘要处理）
        conversation_text = self._format_history(to_compress)
        tool_summary = self._summarize_tool_calls(to_compress)

        # 构建压缩 prompt
        from agent.prompt_templates import COMPRESS_PROMPT_TEMPLATE

        # 构建自定义指令部分
        custom_section = ""
        if compact_instructions:
            custom_section = f"\n## 自定义压缩指令\n{compact_instructions}\n"

        # 构建工具摘要部分
        tool_section = ""
        if tool_summary:
            tool_section = f"\n## 工具调用结果摘要（关键事实）\n{tool_summary}\n"

        # 压缩级别指令
        level_instructions = {
            "soft": "请保留尽可能多的细节和上下文，包括具体的商品信息、价格和用户偏好。",
            "medium": "请在保留关键信息的前提下精简内容，优先保留未完成的任务和重要决策结果。",
            "hard": "请极度精简，仅保留最核心结论和未完成的任务，省略已完成操作的过程细节。",
        }

        compress_prompt = COMPRESS_PROMPT_TEMPLATE.format(
            existing_summary=existing_summary or "（无）",
            conversation=conversation_text,
            tool_call_summary=tool_section,
            compact_instructions=custom_section,
            level_instruction=level_instructions.get(level, ""),
        )

        messages = [
            {"role": "system", "content": "你是一个对话摘要助手。请严格按照要求输出结构化摘要。"},
            {"role": "user", "content": compress_prompt},
        ]

        # hard 级别允许更长的摘要 token 预算
        max_summary_tokens = 800 if level != "hard" else 500

        try:
            summary = self.llm.chat(
                messages=messages,
                temperature=0.1,
                max_tokens=max_summary_tokens,
            )
        except Exception as e:
            print(f"⚠️ 上下文压缩失败: {e}")
            summary = existing_summary or ""

        # 计算压缩后 token
        summary_tokens = self.estimator.estimate_tokens(summary)
        kept_tokens = self.estimator.estimate_messages_tokens(to_keep)
        tokens_after = summary_tokens + kept_tokens

        # 更新统计
        self._stats["compress_count"] += 1
        self._stats["total_tokens_before"] += tokens_before
        self._stats["total_tokens_after"] += tokens_after

        stats = {
            "tokens_before": tokens_before,
            "tokens_after": tokens_after,
            "messages_compressed": len(to_compress),
            "messages_kept": len(to_keep),
        }

        return {
            "summary": summary.strip(),
            "kept_history": to_keep,
            "level": level,
            "stats": stats,
        }

    def get_stats(self) -> dict:
        """获取累计压缩统计"""
        saved = self._stats["total_tokens_before"] - self._stats["total_tokens_after"]
        return {
            **self._stats,
            "total_tokens_saved": saved,
            "save_ratio": round(saved / max(self._stats["total_tokens_before"], 1), 2),
        }

    def _format_history(self, history: list[dict]) -> str:
        """将历史消息格式化为文本，对工具调用结果做精简处理"""
        lines = []
        for msg in history:
            role = "用户" if msg["role"] == "user" else "客服"
            content = msg.get('content', '')
            if "Final Answer:" in content:
                content = content.split("Final Answer:")[-1].strip()
            elif "Observation:" in content:
                # 工具调用消息：精简 Observation 部分
                parts = content.split("Observation:", 1)
                thought_action = parts[0].strip()
                observation = parts[1].strip() if len(parts) > 1 else ""
                # 截断过长的 Observation（保留前200字符）
                if len(observation) > 200:
                    observation = observation[:200] + "...[已截断]"
                content = f"{thought_action}\nObservation: {observation}"
            else:
                content = content.strip()
            lines.append(f"{role}: {content}")
        return "\n".join(lines)

    def _summarize_tool_calls(self, history: list[dict]) -> str:
        """提取对话中工具调用的关键结果摘要"""
        tool_results = []
        for msg in history:
            content = msg.get("content", "")
            if msg.get("role") == "assistant" and "Action:" in content and "Observation:" in content:
                # 提取 Action 名称
                action_match = re.search(r'Action:\s*(\w+)\(', content)
                # 提取 Observation 结果（精简版）
                obs_match = re.search(r'Observation:\s*(.+)', content, re.DOTALL)

                if action_match and obs_match:
                    action_name = action_match.group(1)
                    obs_text = obs_match.group(1).strip()
                    # 截取前150字符的摘要
                    if len(obs_text) > 150:
                        obs_text = obs_text[:150] + "..."
                    tool_results.append(f"- {action_name}: {obs_text}")

        if not tool_results:
            return ""
        return "\n".join(tool_results)


# ==================== 用户画像管理 ====================

class UserProfileManager:
    """
    用户画像管理器 — 持久化用户偏好信息
    从对话中自动提取用户偏好（尺码、品牌、风格等），方便后续推荐。
    """

    DEFAULT_PROFILE = {
        "shoe_size": None,
        "clothing_size": None,
        "preferred_brands": [],
        "price_range": None,
        "style_preferences": [],
        "skin_type": None,
        "allergies": [],
        "address_preference": None,
        "notes": [],
    }

    def __init__(self, llm_client=None):
        self.llm = llm_client
        self.profiles_dir = "data/profiles"
        os.makedirs(self.profiles_dir, exist_ok=True)

    def _get_file_path(self, user_id: str) -> str:
        return os.path.join(self.profiles_dir, f"{user_id}.md")

    def _parse_from_md(self, filepath: str) -> Optional[dict]:
        if not os.path.exists(filepath):
            return None
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()
                match = re.search(r'```json\n(.*?)\n```', content, re.DOTALL)
                if match:
                    # 返回解析出的字典，对不全的键会用 defaults 补齐（在外部进行）
                    parsed = json.loads(match.group(1))
                    # 确保包含所有 DEFAULT_PROFILE 的键
                    result = dict(self.DEFAULT_PROFILE)
                    result.update(parsed)
                    return result
        except Exception as e:
            print(f"⚠️ 解析用户画像文件失败: {e}")
        return None

    def _serialize_to_md(self, user_id: str, profile_data: dict) -> str:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        json_str = json.dumps(profile_data, ensure_ascii=False, indent=2)
        summary_text = self.get_profile_summary(user_id, profile_data=profile_data)
        
        md_content = f"""# 用户画像: {user_id}
更新时间: {now}

## 核心配置 (JSON)
此部分用于程序解析，请保持 JSON 格式正确。

```json
{json_str}
```

## 易读摘要 (预览)
{summary_text}
"""
        return md_content

    def _save_to_md(self, user_id: str, profile_data: dict):
        filepath = self._get_file_path(user_id)
        md_content = self._serialize_to_md(user_id, profile_data)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(md_content)

    def get_profile(self, user_id: str) -> dict:
        """获取用户画像"""
        filepath = self._get_file_path(user_id)
        
        # 1. 尝试从 markdown 加载
        profile = self._parse_from_md(filepath)
        if profile is not None:
            return profile

        # 2. 尝试从 SQLite 加载（作为向前兼容的迁移逻辑）
        conn = _get_db()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT profile_data FROM user_profiles WHERE user_id = ?",
                (user_id,)
            )
            row = cursor.fetchone()
            if row:
                profile = json.loads(row["profile_data"])
                # 补全缺少的字段
                full_profile = dict(self.DEFAULT_PROFILE)
                full_profile.update(profile)
                
                # 迁移保存为 markdown
                self._save_to_md(user_id, full_profile)
                return full_profile
        except Exception as e:
            print(f"⚠️ 无法从数据库迁移画像: {e}")
        finally:
            conn.close()

        # 3. 都没有则返回默认值并保存为一个占位文件
        default_p = dict(self.DEFAULT_PROFILE)
        self._save_to_md(user_id, default_p)
        return default_p

    def update_profile(self, user_id: str, updates: dict):
        """更新用户画像（增量合并）"""
        current = self.get_profile(user_id)

        # 增量合并逻辑
        for key, value in updates.items():
            if value is None:
                continue
            if key in current:
                if isinstance(current[key], list) and isinstance(value, list):
                    # 列表类型：合并去重
                    merged = list(set(current[key] + value))
                    current[key] = merged
                elif isinstance(current[key], list) and isinstance(value, str):
                    # 向列表追加
                    if value not in current[key]:
                        current[key].append(value)
                else:
                    # 标量类型：覆盖
                    current[key] = value

        # 写入 markdown 文件
        self._save_to_md(user_id, current)

        # 同时也向 SQLite 写一份（可选的后备留档，这步如果不需要也可以删掉，但保留能兼容其它读取）
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        profile_json = json.dumps(current, ensure_ascii=False)
        conn = _get_db()
        try:
            conn.execute(
                "INSERT INTO user_profiles (user_id, profile_data, updated_at) "
                "VALUES (?, ?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET profile_data = ?, updated_at = ?",
                (user_id, profile_json, now, profile_json, now)
            )
            conn.commit()
        except Exception as e:
            pass
        finally:
            conn.close()

    def get_profile_summary(self, user_id: str, profile_data: dict = None) -> str:
        """生成用户画像摘要文本（用于注入到 system prompt 和 markdown 中）"""
        profile = profile_data if profile_data is not None else self.get_profile(user_id)

        parts = []
        if profile.get("shoe_size"):
            parts.append(f"鞋码: {profile['shoe_size']}")
        if profile.get("clothing_size"):
            parts.append(f"衣服尺码: {profile['clothing_size']}")
        if profile.get("preferred_brands"):
            parts.append(f"偏好品牌: {', '.join(profile['preferred_brands'])}")
        if profile.get("price_range"):
            parts.append(f"价格偏好: {profile['price_range']}")
        if profile.get("style_preferences"):
            parts.append(f"风格偏好: {', '.join(profile['style_preferences'])}")
        if profile.get("skin_type"):
            parts.append(f"肤质: {profile['skin_type']}")
        if profile.get("allergies"):
            parts.append(f"过敏信息: {', '.join(profile['allergies'])}")
        if profile.get("address_preference"):
            parts.append(f"常用地址: {profile['address_preference']}")
        if profile.get("notes"):
            parts.append(f"备注: {'; '.join(profile['notes'][-5:])}")  # 只显示最近5条

        if not parts:
            return "暂无用户偏好记录"

        return "\n".join(parts)

    def extract_and_update(self, user_id: str, conversation: list[dict]):
        """
        从对话中自动提取用户偏好并更新画像。
        仅在检测到新偏好时更新数据库。
        """
        if not self.llm or not conversation:
            return

        from agent.prompt_templates import PROFILE_EXTRACT_TEMPLATE

        # 只取最近的几轮对话进行分析
        recent = conversation[-10:]

        def _clean_content(content):
            if "Final Answer:" in content:
                return content.split("Final Answer:")[-1].strip()
            return content.strip()

        conv_text = "\n".join(
            f"{'用户' if m['role'] == 'user' else '客服'}: {_clean_content(m['content'])}"
            for m in recent
        )

        current_profile = self.get_profile(user_id)
        current_json = json.dumps(current_profile, ensure_ascii=False, indent=2)

        prompt = PROFILE_EXTRACT_TEMPLATE.format(
            conversation=conv_text,
            current_profile=current_json,
        )

        messages = [
            {"role": "system", "content": "你是用户画像分析助手。只输出 JSON，不要输出其他内容。"},
            {"role": "user", "content": prompt},
        ]

        try:
            result = self.llm.chat(
                messages=messages,
                temperature=0.1,
                max_tokens=500,
            )

            # 解析 JSON
            result = result.strip()
            # 处理可能的 markdown 代码块
            if result.startswith("```"):
                result = result.split("\n", 1)[1]
                if result.endswith("```"):
                    result = result[:-3]
                result = result.strip()

            updates = json.loads(result)

            # 检查是否有有效更新
            has_update = False
            for key, value in updates.items():
                if value is not None and value != "" and value != []:
                    has_update = True
                    break

            if has_update:
                self.update_profile(user_id, updates)
                print(f"📝 用户画像已更新: {user_id} -> {updates}")

        except (json.JSONDecodeError, Exception) as e:
            # 提取失败静默处理，不影响主流程
            print(f"⚠️ 画像提取未成功（可忽略）: {e}")
