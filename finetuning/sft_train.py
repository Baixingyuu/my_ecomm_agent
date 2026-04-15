"""
SFT 监督微调脚本
使用 LoRA 对基础模型进行电商客服 ReAct 格式微调。

Usage:
    python -m finetuning.sft_train --dataset data/training/agent_data.jsonl
"""

import torch
import os
import argparse
from datasets import load_dataset
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    BitsAndBytesConfig,
    TrainingArguments,
)
from peft import LoraConfig, prepare_model_for_kbit_training
from trl import SFTTrainer


# 默认配置
DEFAULT_CONFIG = {
    "dataset_path": "data/training/agent_data.jsonl",
    "model_id": "Qwen/Qwen1.5-7B-Chat",
    "local_model_path": None,  # 如果有本地模型则填路径
    "output_dir": "output/sft_runs",
    "lora_r": 64,
    "lora_alpha": 128,
    "learning_rate": 2e-5,
    "num_epochs": 4,
    "batch_size": 4,
    "gradient_accumulation_steps": 4,
}

SYSTEM_PROMPT = "你是一个专业的电商智能助手。请根据用户的输入，自主决定调用工具获取信息，并通过推理解决用户的问题。"


def load_and_format_data(file_path):
    """加载并格式化训练数据"""
    print(f"Loading dataset from {file_path}...")
    dataset = load_dataset("json", data_files=file_path)

    def format_instruction(example):
        prompt = f"""<|im_start|>system
{SYSTEM_PROMPT}<|im_end|>
<|im_start|>user
{example['input']}<|im_end|>
<|im_start|>assistant
{example['output']}<|im_end|>"""
        return {"text": prompt}

    processed = dataset["train"].map(format_instruction, remove_columns=dataset["train"].column_names)
    split = processed.train_test_split(test_size=0.1, seed=42)

    print(f"Total samples: {len(processed)}")
    return split["train"], split["test"]


def get_model_and_tokenizer(config):
    """加载模型和分词器（4-bit 量化）"""
    model_path = config.get("local_model_path") or config["model_id"]

    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_use_double_quant=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
    )

    model = AutoModelForCausalLM.from_pretrained(
        model_path,
        quantization_config=bnb_config,
        device_map="auto",
        torch_dtype=torch.bfloat16,
        trust_remote_code=True,
    )
    model = prepare_model_for_kbit_training(model)

    tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    return model, tokenizer


def train(config=None):
    """执行 SFT 训练"""
    config = config or DEFAULT_CONFIG

    train_data, eval_data = load_and_format_data(config["dataset_path"])
    model, tokenizer = get_model_and_tokenizer(config)

    lora_config = LoraConfig(
        r=config["lora_r"],
        lora_alpha=config["lora_alpha"],
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    )

    training_args = TrainingArguments(
        output_dir=config["output_dir"],
        num_train_epochs=config["num_epochs"],
        per_device_train_batch_size=config["batch_size"],
        gradient_accumulation_steps=config["gradient_accumulation_steps"],
        optim="paged_adamw_8bit",
        learning_rate=config["learning_rate"],
        bf16=True,
        logging_steps=10,
        eval_strategy="steps",
        eval_steps=50,
        save_strategy="steps",
        save_steps=100,
        load_best_model_at_end=True,
        gradient_checkpointing=True,
        report_to=["tensorboard"],
        run_name="ecomm-agent-sft",
    )

    trainer = SFTTrainer(
        model=model,
        args=training_args,
        train_dataset=train_data,
        eval_dataset=eval_data,
        peft_config=lora_config,
        processing_class=tokenizer,
    )

    print("🚀 Starting SFT training...")
    trainer.train()

    final_dir = os.path.join(config["output_dir"], "final_lora_adapters")
    trainer.model.save_pretrained(final_dir)
    tokenizer.save_pretrained(final_dir)
    print(f"✅ Training complete. Adapters saved to {final_dir}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SFT Training")
    parser.add_argument("--dataset", default=DEFAULT_CONFIG["dataset_path"])
    parser.add_argument("--model", default=DEFAULT_CONFIG["model_id"])
    parser.add_argument("--output", default=DEFAULT_CONFIG["output_dir"])
    parser.add_argument("--epochs", type=int, default=DEFAULT_CONFIG["num_epochs"])
    args = parser.parse_args()

    config = DEFAULT_CONFIG.copy()
    config["dataset_path"] = args.dataset
    config["model_id"] = args.model
    config["output_dir"] = args.output
    config["num_epochs"] = args.epochs

    train(config)
