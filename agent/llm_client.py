"""
LLM 客户端 — 支持 API 调用 (DeepSeek) 和本地模型 (transformers)
通过 .env 中的 LLM_BACKEND 切换模式。
"""

import os
import json
from dotenv import load_dotenv

load_dotenv()


class LLMClient:
    """统一的 LLM 调用客户端"""

    def __init__(self, backend: str = None):
        self.backend = backend or os.environ.get("LLM_BACKEND", "api")

        if self.backend == "api":
            self._init_api_client()
        elif self.backend == "local":
            self._init_local_model()
        else:
            raise ValueError(f"不支持的 LLM backend: {self.backend}。有效值: api, local")

    def _init_api_client(self):
        """初始化 API 客户端 (DeepSeek / OpenAI compatible)"""
        from openai import OpenAI

        base_url = os.environ.get("API_BASE_URL", "https://api.deepseek.com/v1")
        api_key = os.environ.get("API_KEY", "")
        self.model = os.environ.get("API_MODEL", "deepseek-chat")

        if not api_key:
            raise ValueError("API_KEY 未配置，请检查 .env 文件")

        self.client = OpenAI(
            api_key=api_key,
            base_url=base_url,
        )
        print(f"🤖 LLM 初始化完成 [API 模式] — Model: {self.model}")

    def _init_local_model(self):
        """初始化本地模型 (transformers + LoRA)"""
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        model_path = os.environ.get(
            "LOCAL_MODEL_PATH",
            "/amax/bxy/llamafactory/llamafactory_data/output/qwen2_tiktok_lora"
        )

        print(f"🤖 正在加载本地模型: {model_path}")
        self.tokenizer = AutoTokenizer.from_pretrained(
            model_path, trust_remote_code=True
        )
        self.local_model = AutoModelForCausalLM.from_pretrained(
            model_path,
            torch_dtype=torch.bfloat16,
            device_map="auto",
            trust_remote_code=True,
        )
        print("✅ 本地模型加载完成")

    def chat(self, messages: list[dict], stop: list[str] = None,
             temperature: float = 0.1, max_tokens: int = 1024) -> str:
        """
        统一聊天接口。
        :param messages: [{"role": "system"|"user"|"assistant", "content": "..."}]
        :param stop: 停止词列表
        :param temperature: 温度
        :param max_tokens: 最大生成 token 数
        :return: 生成的文本内容
        """
        if self.backend == "api":
            return self._chat_api(messages, stop, temperature, max_tokens)
        else:
            return self._chat_local(messages, stop, temperature, max_tokens)

    def _chat_api(self, messages, stop, temperature, max_tokens) -> str:
        """通过 API 调用"""
        kwargs = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if stop:
            kwargs["stop"] = stop

        response = self.client.chat.completions.create(**kwargs)
        return response.choices[0].message.content

    def _chat_local(self, messages, stop, temperature, max_tokens) -> str:
        """通过本地模型推理"""
        prompt = self.tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        inputs = self.tokenizer(prompt, return_tensors="pt").to(self.local_model.device)

        import torch
        gen_kwargs = {
            "max_new_tokens": max_tokens,
            "do_sample": temperature > 0,
            "temperature": temperature if temperature > 0 else None,
        }

        if stop:
            gen_kwargs["stop_strings"] = stop
            gen_kwargs["tokenizer"] = self.tokenizer

        with torch.no_grad():
            outputs = self.local_model.generate(**inputs, **gen_kwargs)

        new_tokens = outputs[0][inputs["input_ids"].shape[-1]:]
        return self.tokenizer.decode(new_tokens, skip_special_tokens=True)
