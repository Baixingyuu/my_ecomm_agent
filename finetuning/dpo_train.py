"""
DPO 直接偏好优化脚本
在 SFT 基础上进行偏好对齐。

Usage:
    python -m finetuning.dpo_train --sft_model output/sft_runs/final_lora_adapters
"""

import torch
import os
import argparse
from datasets import load_dataset
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    BitsAndBytesConfig,
)
from peft import PeftModel, prepare_model_for_kbit_training
from trl import DPOConfig, DPOTrainer


DEFAULT_CONFIG = {
    "sft_model_path": "output/sft_runs/final_lora_adapters",
    "base_model_path": "model/base",
    "dataset_path": "data/training/agent_dpo_dataset.jsonl",
    "output_dir": "output/dpo_runs",
    "beta": 0.1,
    "learning_rate": 5e-6,
    "lora_r": 64,
    "lora_alpha": 128,
    "num_epochs": 3,
}


def get_model_and_tokenizer(config):
    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_use_double_quant=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
    )

    base_model = AutoModelForCausalLM.from_pretrained(
        config["base_model_path"],
        quantization_config=bnb_config,
        device_map="auto",
        torch_dtype=torch.bfloat16,
        trust_remote_code=True,
    )
    base_model = prepare_model_for_kbit_training(base_model)

    print(f"Loading SFT adapters from {config['sft_model_path']}...")
    model = PeftModel.from_pretrained(
        base_model, config["sft_model_path"],
        is_trainable=True, adapter_name="default"
    )

    tokenizer = AutoTokenizer.from_pretrained(config["base_model_path"], trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "left"

    return model, tokenizer


def train_dpo(config=None):
    config = config or DEFAULT_CONFIG
    dataset = load_dataset("json", data_files=config["dataset_path"], split="train")
    model, tokenizer = get_model_and_tokenizer(config)

    training_args = DPOConfig(
        output_dir=config["output_dir"],
        beta=config["beta"],
        num_train_epochs=config["num_epochs"],
        per_device_train_batch_size=2,
        gradient_accumulation_steps=4,
        learning_rate=config["learning_rate"],
        lr_scheduler_type="cosine",
        bf16=True,
        logging_steps=5,
        save_strategy="steps",
        save_steps=50,
        max_prompt_length=512,
        max_length=1536,
        remove_unused_columns=False,
        report_to="tensorboard",
        run_name="ecomm-agent-dpo",
    )

    trainer = DPOTrainer(
        model=model, args=training_args,
        train_dataset=dataset, processing_class=tokenizer,
    )

    print("🚀 Starting DPO training...")
    trainer.train()

    final_dir = os.path.join(config["output_dir"], "final_dpo_adapters")
    trainer.model.save_pretrained(final_dir)
    tokenizer.save_pretrained(final_dir)
    print(f"✅ DPO complete. Adapters saved to {final_dir}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sft_model", default=DEFAULT_CONFIG["sft_model_path"])
    parser.add_argument("--dataset", default=DEFAULT_CONFIG["dataset_path"])
    parser.add_argument("--output", default=DEFAULT_CONFIG["output_dir"])
    args = parser.parse_args()

    config = DEFAULT_CONFIG.copy()
    config["sft_model_path"] = args.sft_model
    config["dataset_path"] = args.dataset
    config["output_dir"] = args.output
    train_dpo(config)
