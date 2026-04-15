"""
Action 解析器
解析 LLM 输出中的 Action: tool_name(params) 格式为结构化调用。
"""

import re
import json
from typing import Optional


def parse_action(text: str) -> Optional[dict]:
    """
    从 LLM 输出文本中解析 Action 调用。

    支持的格式:
      Action: tool_name(param1="value1", param2="value2")
      Action: tool_name(param1="value1", param2=123)
      Action: tool_name()

    Returns:
        dict with {"tool_name": str, "params": dict} or None
    """
    # 匹配 Action: tool_name(...) 格式
    action_match = re.search(r"Action:\s*(\w+)\((.*?)\)\s*$", text, re.MULTILINE | re.DOTALL)
    if not action_match:
        return None

    tool_name = action_match.group(1)
    args_str = action_match.group(2).strip()

    params = {}
    if args_str:
        params = _parse_params(args_str)

    return {"tool_name": tool_name, "params": params}


def _parse_params(args_str: str) -> dict:
    """
    解析参数字符串为字典。
    支持多种格式：
      key="value"
      key='value'
      key=value
      key=None
      key=123
    """
    params = {}

    # 尝试 JSON 风格解析
    if args_str.startswith("{"):
        try:
            return json.loads(args_str)
        except json.JSONDecodeError:
            pass

    # 使用正则匹配 key=value 对
    # 匹配带引号的值: key="value" 或 key='value'
    pattern_quoted = r'(\w+)\s*=\s*["\']([^"\']*)["\']'
    # 匹配不带引号的值: key=value
    pattern_unquoted = r'(\w+)\s*=\s*([^,\)"\'\s]+)'

    # 先匹配带引号的
    for match in re.finditer(pattern_quoted, args_str):
        key, value = match.group(1), match.group(2)
        params[key] = value

    # 再匹配不带引号的（不覆盖已有的）
    for match in re.finditer(pattern_unquoted, args_str):
        key, value = match.group(1), match.group(2)
        if key not in params:
            # 类型转换
            if value == "None" or value == "null":
                params[key] = None
            elif value.isdigit():
                params[key] = int(value)
            else:
                try:
                    params[key] = float(value)
                except ValueError:
                    params[key] = value

    return params


def has_final_answer(text: str) -> bool:
    """检查文本中是否包含 Final Answer"""
    return "Final Answer:" in text


def extract_final_answer(text: str) -> str:
    """提取 Final Answer 内容"""
    match = re.search(r"Final Answer:\s*(.*)", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return text


def extract_thought(text: str) -> Optional[str]:
    """提取 Thought 内容"""
    match = re.search(r"Thought:\s*(.*?)(?:Action:|Final Answer:|$)", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return None
