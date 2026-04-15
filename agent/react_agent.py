"""
ReAct Agent — 核心推理循环
实现 Thought → Action → Observation 的多轮推理。
集成记忆系统：上下文压缩 + 用户画像。
"""

import json
from typing import Generator
from agent.llm_client import LLMClient
from agent.prompt_templates import build_system_prompt
from agent.tool_parser import parse_action, has_final_answer, extract_final_answer, extract_thought
from agent.memory_manager import ContextCompressor, UserProfileManager
from tools.base import ToolRegistry, create_default_registry


class ReActAgent:
    """ReAct 推理 Agent"""

    MAX_ITERATIONS = 5  # 最大推理轮次

    def __init__(self, llm_client: LLMClient = None, registry: ToolRegistry = None,
                 user_id: str = "U10001"):
        self.llm = llm_client or LLMClient()
        self.registry = registry or create_default_registry()
        self.user_id = user_id

        # 记忆系统组件
        self.compressor = ContextCompressor(llm_client=self.llm)
        self.profile_mgr = UserProfileManager(llm_client=self.llm)

    def _build_messages(self, user_input: str, history: list[dict] = None,
                        session_summary: str = None,
                        compact_instructions: str = None) -> list[dict]:
        """
        构建 LLM 消息列表，包含用户画像和会话摘要注入。
        如果历史过长，自动触发上下文压缩（Claude Code 风格多级压缩）。
        """
        # 获取用户画像摘要
        user_profile = self.profile_mgr.get_profile_summary(self.user_id)

        # 检查压缩级别
        effective_history = list(history) if history else []
        effective_summary = session_summary
        compression_stats = None

        level = self.compressor.get_compression_level(effective_history)
        if level != "none":
            compress_result = self.compressor.compress(
                effective_history,
                existing_summary=session_summary,
                compact_instructions=compact_instructions,
            )
            effective_summary = compress_result["summary"]
            effective_history = compress_result["kept_history"]
            compression_stats = compress_result["stats"]
            stats = compress_result["stats"]
            print(
                f"📦 上下文压缩 [{level}]: "
                f"{stats['messages_compressed']+stats['messages_kept']} 条 → "
                f"{stats['messages_kept']} 条 + 摘要 | "
                f"Token: {stats['tokens_before']} → {stats['tokens_after']} "
                f"(节省 {stats['tokens_before']-stats['tokens_after']})"
            )

        # 构建 system prompt
        system_prompt = build_system_prompt(
            tool_descriptions=self.registry.get_tool_descriptions(),
            user_id=self.user_id,
            user_profile=user_profile,
            session_summary=effective_summary,
        )

        messages = [{"role": "system", "content": system_prompt}]

        # 加入历史消息
        if effective_history:
            messages.extend(effective_history)

        # 加入当前用户输入
        messages.append({"role": "user", "content": user_input})

        return messages, effective_summary, compression_stats

    def chat(self, user_input: str, history: list[dict] = None,
             session_summary: str = None,
             compact_instructions: str = None) -> dict:
        """
        处理一次用户输入，返回完整的推理结果。

        :param user_input: 用户输入文本
        :param history: 对话历史 (可选)
        :param session_summary: 会话摘要 (可选，来自上下文压缩)
        :param compact_instructions: 自定义压缩指令 (可选)
        :return: {
            "answer": "最终回复",
            "steps": [{"type": "thought|action|observation|answer", "content": "..."}],
            "history": [更新后的对话历史],
            "summary": "更新后的摘要（如果触发了压缩）",
            "compression_stats": {压缩统计} | None
        }
        """
        messages, updated_summary, compression_stats = self._build_messages(
            user_input, history, session_summary, compact_instructions
        )

        steps = []
        final_answer = None

        for step in range(self.MAX_ITERATIONS):
            # 调用 LLM
            response = self.llm.chat(
                messages=messages,
                stop=["Observation:"],
                temperature=0.1,
                max_tokens=1024,
            )

            # 记录 Thought
            thought = extract_thought(response)
            if thought:
                steps.append({"type": "thought", "content": thought})

            # 检查是否有 Final Answer
            if has_final_answer(response):
                final_answer = extract_final_answer(response)
                steps.append({"type": "answer", "content": final_answer})
                # 将完整回复加入历史
                messages.append({"role": "assistant", "content": response})
                break

            # 解析 Action
            action = parse_action(response)
            if action:
                tool_name = action["tool_name"]
                params = action["params"]

                steps.append({
                    "type": "action",
                    "content": f"{tool_name}({json.dumps(params, ensure_ascii=False)})"
                })

                # 执行工具
                observation = self.registry.execute(tool_name, params)
                steps.append({"type": "observation", "content": observation})

                # 将 Thought + Action + Observation 拼接加入消息
                full_content = response.rstrip() + f"\nObservation: {observation}"
                messages.append({"role": "assistant", "content": full_content})
            else:
                # 既没有 Action 也没有 Final Answer，视为直接回复
                final_answer = response.strip()
                steps.append({"type": "answer", "content": final_answer})
                messages.append({"role": "assistant", "content": response})
                break

        # 如果迭代耗尽仍无 Final Answer
        if final_answer is None:
            final_answer = "抱歉，我暂时无法完全解决您的问题。建议您联系人工客服获取更多帮助。"
            steps.append({"type": "answer", "content": final_answer})

        # 构建返回的 history（去掉 system prompt）
        updated_history = [m for m in messages if m["role"] != "system"]

        # 异步提取用户画像（不阻塞主流程）
        try:
            self.profile_mgr.extract_and_update(self.user_id, updated_history)
        except Exception as e:
            print(f"⚠️ 画像提取异常（不影响主流程）: {e}")

        return {
            "answer": final_answer,
            "steps": steps,
            "history": updated_history,
            "summary": updated_summary,
            "compression_stats": compression_stats,
        }

    def chat_stream(self, user_input: str, history: list[dict] = None,
                    session_summary: str = None,
                    compact_instructions: str = None) -> Generator[dict, None, None]:
        """
        流式版本 — 逐步 yield 每个推理步骤。
        用于 WebSocket 实时推送。

        :yields: {"type": "thought|action|observation|answer", "content": "..."}
        最后一个 yield 包含 {"type": "meta", "history": [...], "summary": "...", "compression_stats": {...}}
        """
        messages, updated_summary, compression_stats = self._build_messages(
            user_input, history, session_summary, compact_instructions
        )

        # 如果发生了压缩，先 yield 压缩事件
        if compression_stats:
            yield {"type": "context_compact", "stats": compression_stats}

        all_steps = []

        for step in range(self.MAX_ITERATIONS):
            response = self.llm.chat(
                messages=messages,
                stop=["Observation:"],
                temperature=0.1,
                max_tokens=1024,
            )

            thought = extract_thought(response)
            if thought:
                yield {"type": "thought", "content": thought}
                all_steps.append({"type": "thought", "content": thought})

            if has_final_answer(response):
                final = extract_final_answer(response)
                yield {"type": "answer", "content": final}

                # 构建最终历史
                messages.append({"role": "assistant", "content": response})
                updated_history = [m for m in messages if m["role"] != "system"]

                # 异步提取用户画像
                try:
                    self.profile_mgr.extract_and_update(self.user_id, updated_history)
                except Exception:
                    pass

                yield {
                    "type": "meta",
                    "history": updated_history,
                    "summary": updated_summary,
                    "compression_stats": compression_stats,
                    "steps": all_steps + [{"type": "answer", "content": final}],
                }
                return

            action = parse_action(response)
            if action:
                tool_name = action["tool_name"]
                params = action["params"]
                yield {
                    "type": "action",
                    "content": f"{tool_name}({json.dumps(params, ensure_ascii=False)})"
                }
                all_steps.append({
                    "type": "action",
                    "content": f"{tool_name}({json.dumps(params, ensure_ascii=False)})"
                })

                observation = self.registry.execute(tool_name, params)
                yield {"type": "observation", "content": observation}
                all_steps.append({"type": "observation", "content": observation})

                full_content = response.rstrip() + f"\nObservation: {observation}"
                messages.append({"role": "assistant", "content": full_content})
            else:
                final = response.strip()
                yield {"type": "answer", "content": final}

                messages.append({"role": "assistant", "content": response})
                updated_history = [m for m in messages if m["role"] != "system"]

                try:
                    self.profile_mgr.extract_and_update(self.user_id, updated_history)
                except Exception:
                    pass

                yield {
                    "type": "meta",
                    "history": updated_history,
                    "summary": updated_summary,
                    "compression_stats": compression_stats,
                    "steps": all_steps + [{"type": "answer", "content": final}],
                }
                return

        # 迭代耗尽
        fallback = "抱歉，我暂时无法完全解决您的问题。建议您联系人工客服获取更多帮助。"
        yield {"type": "answer", "content": fallback}

        updated_history = [m for m in messages if m["role"] != "system"]
        yield {
            "type": "meta",
            "history": updated_history,
            "summary": updated_summary,
            "compression_stats": compression_stats,
            "steps": all_steps + [{"type": "answer", "content": fallback}],
        }
