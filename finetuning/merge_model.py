"""
LoRA 模型合并脚本
将 LoRA 适配器合并回基础模型，生成可独立部署的完整模型。

Usage:
    python -m finetuning.merge_model --base model/base --adapter output/sft_runs/final_lora_adapters
"""

import torch
import os
import argparse
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel


def merge(base_path, adapter_path, output_path):
    print(f"Loading base model from {base_path}...")
    base_model = AutoModelForCausalLM.from_pretrained(
        base_path, torch_dtype=torch.bfloat16, device_map="auto",
        trust_remote_code=True, local_files_only=True,
    )

    tokenizer = AutoTokenizer.from_pretrained(
        base_path, trust_remote_code=True, local_files_only=True,
    )
    base_model.resize_token_embeddings(len(tokenizer))

    print(f"Loading LoRA adapter from {adapter_path}...")
    model = PeftModel.from_pretrained(base_model, adapter_path)

    print("Merging LoRA weights...")
    merged_model = model.merge_and_unload()

    os.makedirs(output_path, exist_ok=True)
    merged_model.save_pretrained(output_path, safe_serialization=True)
    tokenizer.save_pretrained(output_path)
    print(f"✅ Merged model saved to {output_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True, help="Base model path")
    parser.add_argument("--adapter", required=True, help="LoRA adapter path")
    parser.add_argument("--output", default="output/merged_model", help="Output path")
    args = parser.parse_args()
    merge(args.base, args.adapter, args.output)
