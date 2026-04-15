"""
数据格式转换脚本
将旧版意图识别数据集转换为 ReAct 格式的 Agent 训练数据。

Usage:
    python -m finetuning.data_converter --input data/training/raw_data.jsonl --output data/training/agent_data.jsonl
"""

import os
import json
import argparse
from openai import OpenAI
from tqdm import tqdm
from dotenv import load_dotenv

load_dotenv()

# 使用 .env 中的配置
client = OpenAI(
    api_key=os.environ.get("API_KEY", ""),
    base_url=os.environ.get("API_BASE_URL", "https://api.deepseek.com/v1"),
)
MODEL = os.environ.get("API_MODEL", "deepseek-chat")


# System prompt for data conversion (abbreviated — full version in original project)
CONVERSION_PROMPT = """你是一位专门负责垂直电商 Agent 训练的数据集架构师。
请将旧版数据条目重构为 ReAct 推理链格式。

输出格式：
{
  "instruction": "你是一个专业的电商智能助手。请根据用户的输入，自主决定调用工具获取信息，并通过推理解决用户的问题。",
  "input": "用户原始输入",
  "output": "Thought: ...\\nAction: ...\\nObservation: ...\\nFinal Answer: ..."
}
"""


def convert_item(old_item):
    """转换单条数据"""
    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": CONVERSION_PROMPT},
                {"role": "user", "content": f"请重构: {json.dumps(old_item, ensure_ascii=False)}"},
            ],
            response_format={"type": "json_object"},
        )
        return json.loads(response.choices[0].message.content)
    except Exception as e:
        print(f"\n转换失败: {e}")
        return None


def main(input_file, output_file):
    with open(input_file, "r", encoding="utf-8") as f:
        old_data = [json.loads(line) for line in f]

    print(f"开始重构 {len(old_data)} 条数据...")

    with open(output_file, "a", encoding="utf-8") as f_out:
        for item in tqdm(old_data):
            new_item = convert_item(item)
            if new_item:
                f_out.write(json.dumps(new_item, ensure_ascii=False) + "\n")

    print(f"✅ 完成！输出: {output_file}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    main(args.input, args.output)
