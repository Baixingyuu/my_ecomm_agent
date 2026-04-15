"""
Agent 集成测试
测试 ReAct 循环逻辑和 Action 解析器。
"""

import os
import sys
import json
import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from agent.tool_parser import parse_action, has_final_answer, extract_final_answer, extract_thought


class TestToolParser:
    def test_parse_basic_action(self):
        text = 'Thought: 需要查询订单\nAction: get_order_summary(user_id="U10001", order_id="OD123")'
        result = parse_action(text)
        assert result is not None
        assert result["tool_name"] == "get_order_summary"
        assert result["params"]["user_id"] == "U10001"
        assert result["params"]["order_id"] == "OD123"

    def test_parse_single_param(self):
        text = 'Action: get_tracking_detail(order_id="OD100005")'
        result = parse_action(text)
        assert result["tool_name"] == "get_tracking_detail"
        assert result["params"]["order_id"] == "OD100005"

    def test_parse_no_params(self):
        text = 'Action: system_transfer_human()'
        result = parse_action(text)
        assert result["tool_name"] == "system_transfer_human"
        assert result["params"] == {}

    def test_parse_none_value(self):
        text = 'Action: get_order_summary(user_id="U10001", order_id=None)'
        result = parse_action(text)
        assert result["params"]["user_id"] == "U10001"
        assert result["params"]["order_id"] is None

    def test_no_action(self):
        text = "Thought: 用户在问候\nFinal Answer: 您好，请问有什么需要帮忙的？"
        result = parse_action(text)
        assert result is None

    def test_has_final_answer(self):
        assert has_final_answer("Final Answer: 好的")
        assert not has_final_answer("Thought: 思考中")

    def test_extract_final_answer(self):
        text = "Thought: done\nFinal Answer: 订单已找到，您的物流正在派送中。"
        answer = extract_final_answer(text)
        assert "订单已找到" in answer

    def test_extract_thought(self):
        text = "Thought: 用户想查订单\nAction: get_order_summary()"
        thought = extract_thought(text)
        assert "用户想查订单" in thought

    def test_parse_chinese_params(self):
        text = 'Action: execute_update_address(order_id="OD100001", new_address="北京市海淀区中关村大街1号")'
        result = parse_action(text)
        assert result["params"]["new_address"] == "北京市海淀区中关村大街1号"

    def test_parse_mixed_quotes(self):
        text = "Action: query_knowledge_base(query='退款政策', cat=\"refund_policy\")"
        result = parse_action(text)
        assert result["params"]["query"] == "退款政策"
        assert result["params"]["cat"] == "refund_policy"


# ==================== Token 估算器测试 ====================

class TestTokenEstimator:
    """测试 TokenEstimator 的 token 估算准确性"""

    def setup_method(self):
        from agent.memory_manager import TokenEstimator
        self.estimator = TokenEstimator()

    def test_empty_text(self):
        assert self.estimator.estimate_tokens("") == 0
        assert self.estimator.estimate_tokens(None) == 0

    def test_chinese_text(self):
        text = "您好，请问有什么可以帮到您的？"
        tokens = self.estimator.estimate_tokens(text)
        # 13个中文字符 * 0.6 ≈ 7.8, 加上标点
        assert tokens > 0
        assert tokens < 30  # 不应过度估算

    def test_english_text(self):
        text = "Hello, how can I help you today?"
        tokens = self.estimator.estimate_tokens(text)
        assert tokens > 0
        assert tokens < 20

    def test_mixed_text(self):
        text = "订单号是OD100001，状态是pending"
        tokens = self.estimator.estimate_tokens(text)
        assert tokens > 0

    def test_messages_tokens(self):
        messages = [
            {"role": "user", "content": "你好"},
            {"role": "assistant", "content": "您好，请问有什么可以帮到您？"},
        ]
        tokens = self.estimator.estimate_messages_tokens(messages)
        # 每条消息 4 token 开销 + 内容
        assert tokens >= 8  # 至少 2 * 4 (overhead)

    def test_long_text_proportional(self):
        short = "你好"
        long_text = "你好" * 100
        short_tokens = self.estimator.estimate_tokens(short)
        long_tokens = self.estimator.estimate_tokens(long_text)
        # 长文本的 token 应该大致是短文本的 100 倍
        assert long_tokens > short_tokens * 50


# ==================== 上下文压缩器测试 ====================

class TestContextCompressor:
    """测试 ContextCompressor 的多级压缩逻辑"""

    def setup_method(self):
        from agent.memory_manager import ContextCompressor
        # 使用较小的窗口方便测试
        self.compressor = ContextCompressor(
            llm_client=None,  # 无 LLM，使用简单截断
            max_context_tokens=1000,
        )

    def _make_history(self, n: int, content_size: int = 20) -> list[dict]:
        """生成 n 条测试消息"""
        history = []
        for i in range(n):
            role = "user" if i % 2 == 0 else "assistant"
            content = f"第{i}轮对话内容，" * content_size
            history.append({"role": role, "content": content})
        return history

    def test_no_compression_needed(self):
        """少量消息不触发压缩"""
        history = self._make_history(4, content_size=1)
        level = self.compressor.get_compression_level(history)
        assert level == "none"
        assert not self.compressor.should_compress(history)

    def test_message_count_triggers_medium(self):
        """超过消息条数阈值触发 medium 压缩"""
        # 设置较大窗口以确保是 message count 触发
        from agent.memory_manager import ContextCompressor
        comp = ContextCompressor(llm_client=None, max_context_tokens=100000)
        history = self._make_history(25, content_size=1)
        level = comp.get_compression_level(history)
        assert level == "medium"

    def test_token_ratio_triggers_soft(self):
        """Token 占比 80% 触发 soft 压缩"""
        # MAX_CONTEXT_TOKENS=1000, 80% = 800
        # 生成足够的消息使 token 占比超过 80%
        history = self._make_history(10, content_size=25)
        level = self.compressor.get_compression_level(history)
        # 应该触发 soft 或 hard（取决于实际 token 数）
        assert level in ("soft", "hard")
        assert level != "none"

    def test_compress_returns_stats(self):
        """压缩结果包含统计信息"""
        history = self._make_history(25, content_size=1)
        # 用 large-window compressor 确保 message count 触发
        from agent.memory_manager import ContextCompressor
        comp = ContextCompressor(llm_client=None, max_context_tokens=100000)
        result = comp.compress(history)

        assert "summary" in result
        assert "kept_history" in result
        assert "level" in result
        assert "stats" in result
        assert result["level"] != "none"
        assert result["stats"]["messages_compressed"] > 0
        assert result["stats"]["messages_kept"] > 0

    def test_keep_recent_by_level(self):
        """不同级别保留不同数量的最近消息"""
        from agent.memory_manager import ContextCompressor
        # medium 级别保留 6 条
        comp = ContextCompressor(llm_client=None, max_context_tokens=100000)
        history = self._make_history(25, content_size=1)
        result = comp.compress(history)
        assert result["level"] == "medium"
        assert len(result["kept_history"]) == 6

    def test_tool_call_summarization(self):
        """工具调用摘要提取"""
        history = [
            {"role": "user", "content": "帮我查一下订单OD100001"},
            {"role": "assistant",
             "content": 'Thought: 需要查询订单\nAction: get_order_summary(user_id="U10001", order_id="OD100001")\nObservation: {"order_id": "OD100001", "status": "shipped", "total": 299.0}'},
            {"role": "user", "content": "物流到哪了？"},
            {"role": "assistant",
             "content": 'Thought: 查询物流\nAction: get_tracking_detail(order_id="OD100001")\nObservation: {"carrier": "顺丰", "status": "在途", "location": "北京分拨中心"}'},
        ]
        summary = self.compressor._summarize_tool_calls(history)
        assert "get_order_summary" in summary
        assert "get_tracking_detail" in summary

    def test_compress_with_custom_instructions(self):
        """自定义压缩指令被传入（无 LLM 时不生效但不报错）"""
        from agent.memory_manager import ContextCompressor
        comp = ContextCompressor(llm_client=None, max_context_tokens=100000)
        history = self._make_history(25, content_size=1)
        result = comp.compress(
            history,
            compact_instructions="Focus on order status and tracking info"
        )
        # 即使无 LLM，也应正常返回
        assert "kept_history" in result
        assert result["stats"]["messages_kept"] > 0

    def test_get_stats_accumulates(self):
        """统计信息累积"""
        from agent.memory_manager import ContextCompressor
        comp = ContextCompressor(llm_client=None, max_context_tokens=100000)

        history = self._make_history(25, content_size=1)
        comp.compress(history)
        comp.compress(history)

        stats = comp.get_stats()
        assert stats["compress_count"] == 2
        assert stats["total_tokens_saved"] >= 0

    def test_backward_compat_should_compress(self):
        """向后兼容：should_compress 仍然正常工作"""
        from agent.memory_manager import ContextCompressor
        comp = ContextCompressor(llm_client=None, max_context_tokens=100000)
        small = self._make_history(5, content_size=1)
        large = self._make_history(25, content_size=1)
        assert not comp.should_compress(small)
        assert comp.should_compress(large)

    def test_format_history_truncates_observations(self):
        """格式化历史时截断过长的 Observation"""
        history = [
            {"role": "assistant",
             "content": "Thought: test\nAction: test()\nObservation: " + "x" * 500},
        ]
        formatted = self.compressor._format_history(history)
        # 应包含截断标记
        assert "...[已截断]" in formatted

