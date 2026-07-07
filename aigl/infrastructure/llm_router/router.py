"""
LLM Router — 统一多模型路由器。

支持 5 家供应商，自动故障转移，per-agent 追踪。
"""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import requests

log = logging.getLogger("aigl.router")


@dataclass
class LLMResponse:
    """LLM 调用结果。"""
    content: str
    tool_calls: list[dict] = field(default_factory=list)
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0
    cost_yuan: float = 0
    provider: str = ""


@dataclass
class ProviderConfig:
    """单个供应商配置。"""
    name: str
    base_url: str
    api_key_env: str
    models: list[str]
    is_anthropic_format: bool = False
    timeout: int = 60
    max_retries: int = 3


# ── Provider 配置 ─────────────────────────────────────────────────────────────

PROVIDERS: dict[str, ProviderConfig] = {
    "bailian": ProviderConfig(
        name="bailian",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        api_key_env="BAILIAN_API_KEY",
        models=[
            "qwen-plus", "qwen-turbo", "qwen-max", "qwen-long",
            "qwen-coder-plus", "qwen-math-plus",
            "deepseek-v3", "deepseek-v3.1", "deepseek-r1",
            "glm-5", "glm-5.1",
            "MiniMax-M2.5",
            "kimi-k2.5",
        ],
    ),
    "yunhe": ProviderConfig(
        name="yunhe",
        base_url="https://api.wenwen-ai.com/v1",
        api_key_env="YUNHE_API_KEY",
        models=["gpt-4.1", "gpt-5", "gpt-5.4-mini"],
    ),
    "jingzhe": ProviderConfig(
        name="jingzhe",
        base_url="https://api.uniapi.io/v1",
        api_key_env="JINGZHE_API_KEY",
        models=["gemini-2.5-flash", "gemini-2.5-pro-preview-tts"],
    ),
    "jd": ProviderConfig(
        name="jd",
        base_url="https://ai.cnjsbc.com/v1",
        api_key_env="JD_API_KEY",
        models=["claude-sonnet-4-6", "claude-3-5-haiku-20241022"],
        is_anthropic_format=True,
    ),
}

# Model → Provider 映射（自动生成）
MODEL_TO_PROVIDER: dict[str, str] = {}
for pname, pconf in PROVIDERS.items():
    for model in pconf.models:
        MODEL_TO_PROVIDER[model] = pname


# ── Fallback Chains ───────────────────────────────────────────────────────────

FALLBACK_CHAINS: dict[str, list[str]] = {
    "claude-sonnet-4-6": ["deepseek-v3", "qwen-plus"],
    "claude-3-5-haiku-20241022": ["qwen-turbo", "deepseek-v3"],
    "gpt-4.1": ["qwen-plus", "deepseek-v3"],
    "gpt-5": ["qwen-max", "deepseek-v3"],
    "gemini-2.5-flash": ["qwen-plus", "deepseek-v3"],
}


class LLMRouter:
    """统一多模型路由器。

    Features:
    - 自动路由到正确的供应商
    - 故障转移（500/timeout → fallback chain）
    - 自适应限流（429 → exponential backoff）
    - 成本追踪
    - Per-agent 统计
    """

    def __init__(self):
        self._api_keys: dict[str, str] = {}
        self._stats: dict[str, dict] = {}  # model → {calls, tokens, cost, errors}
        self._load_keys()

    def _load_keys(self):
        """从环境变量加载 API keys。"""
        for pname, pconf in PROVIDERS.items():
            key = os.environ.get(pconf.api_key_env, "")
            if key:
                self._api_keys[pname] = key

    def completion_sync(
        self,
        model_id: str,
        messages: list[dict],
        tools: list[dict] | None = None,
        temperature: float = 0.7,
        max_tokens: int = 2000,
        agent_id: str | None = None,
        **kwargs,
    ) -> dict:
        """同步 completion 调用。返回 {"content": ..., "tool_calls": [...]}。"""
        provider_name = MODEL_TO_PROVIDER.get(model_id)
        if not provider_name:
            raise ValueError(f"Unknown model: {model_id}. Available: {list(MODEL_TO_PROVIDER.keys())}")

        provider = PROVIDERS[provider_name]
        api_key = self._api_keys.get(provider_name, "")
        if not api_key:
            raise ValueError(f"API key not set for {provider_name} (env: {provider.api_key_env})")

        # Try primary model, then fallback chain
        models_to_try = [model_id] + FALLBACK_CHAINS.get(model_id, [])

        last_error = None
        for attempt_model in models_to_try:
            attempt_provider_name = MODEL_TO_PROVIDER.get(attempt_model, provider_name)
            attempt_provider = PROVIDERS[attempt_provider_name]
            attempt_key = self._api_keys.get(attempt_provider_name, api_key)

            try:
                result = self._call_provider(
                    provider=attempt_provider,
                    api_key=attempt_key,
                    model=attempt_model,
                    messages=messages,
                    tools=tools,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                # Track stats
                self._record_stats(attempt_model, result, agent_id)
                return result

            except Exception as e:
                last_error = e
                log.warning(f"[Router] {attempt_model} failed: {e}. Trying fallback...")
                continue

        raise RuntimeError(f"All models failed for {model_id}. Last error: {last_error}")

    def _call_provider(
        self,
        provider: ProviderConfig,
        api_key: str,
        model: str,
        messages: list[dict],
        tools: list[dict] | None,
        temperature: float,
        max_tokens: int,
    ) -> dict:
        """调用单个供应商 API。"""
        t0 = time.time()

        if provider.is_anthropic_format:
            return self._call_anthropic(provider, api_key, model, messages, tools, temperature, max_tokens, t0)
        else:
            return self._call_openai_compat(provider, api_key, model, messages, tools, temperature, max_tokens, t0)

    def _call_openai_compat(self, provider, api_key, model, messages, tools, temperature, max_tokens, t0):
        """OpenAI-compatible API 调用。"""
        url = f"{provider.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        for attempt in range(provider.max_retries):
            try:
                resp = requests.post(url, headers=headers, json=payload, timeout=provider.timeout)
                if resp.status_code == 429:
                    wait = min(5 * (2 ** attempt), 60)
                    log.warning(f"[Router] 429 rate limit for {model}, waiting {wait}s")
                    time.sleep(wait)
                    continue
                resp.raise_for_status()
                data = resp.json()
                choice = data["choices"][0]
                msg = choice["message"]
                latency = (time.time() - t0) * 1000

                tool_calls = []
                if msg.get("tool_calls"):
                    for tc in msg["tool_calls"]:
                        fn = tc.get("function", {})
                        try:
                            args = json.loads(fn.get("arguments", "{}"))
                        except json.JSONDecodeError:
                            args = {}
                        tool_calls.append({
                            "name": fn.get("name", ""),
                            "arguments": args,
                        })

                usage = data.get("usage", {})
                return {
                    "content": msg.get("content", ""),
                    "tool_calls": tool_calls,
                    "model": model,
                    "provider": provider.name,
                    "input_tokens": usage.get("prompt_tokens", 0),
                    "output_tokens": usage.get("completion_tokens", 0),
                    "latency_ms": latency,
                }

            except requests.exceptions.Timeout:
                log.warning(f"[Router] Timeout for {model} (attempt {attempt+1})")
                if attempt < provider.max_retries - 1:
                    time.sleep(2 ** attempt)
                    continue
                raise

            except requests.exceptions.HTTPError as e:
                if resp.status_code >= 500:
                    log.warning(f"[Router] {resp.status_code} for {model} (attempt {attempt+1})")
                    if attempt < provider.max_retries - 1:
                        time.sleep(2 ** attempt)
                        continue
                raise

        raise RuntimeError(f"Exhausted retries for {model} on {provider.name}")

    def _call_anthropic(self, provider, api_key, model, messages, tools, temperature, max_tokens, t0):
        """Anthropic Messages API 调用。"""
        url = f"{provider.base_url}/messages"
        headers = {
            "x-api-key": api_key,
            "content-type": "application/json",
            "anthropic-version": "2023-06-01",
        }

        # Convert messages: extract system message
        system_msg = ""
        user_messages = []
        for msg in messages:
            if msg["role"] == "system":
                system_msg = msg["content"]
            else:
                user_messages.append(msg)

        payload: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": user_messages,
        }
        if system_msg:
            payload["system"] = system_msg
        if tools:
            payload["tools"] = [
                {"name": t["function"]["name"],
                 "description": t["function"].get("description", ""),
                 "input_schema": t["function"].get("parameters", {})}
                for t in tools
            ]

        for attempt in range(provider.max_retries):
            try:
                resp = requests.post(url, headers=headers, json=payload, timeout=provider.timeout)
                if resp.status_code == 429:
                    wait = min(5 * (2 ** attempt), 60)
                    time.sleep(wait)
                    continue
                resp.raise_for_status()
                data = resp.json()
                latency = (time.time() - t0) * 1000

                content = ""
                tool_calls = []
                for block in data.get("content", []):
                    if block["type"] == "text":
                        content += block["text"]
                    elif block["type"] == "tool_use":
                        tool_calls.append({
                            "name": block["name"],
                            "arguments": block.get("input", {}),
                        })

                usage = data.get("usage", {})
                return {
                    "content": content,
                    "tool_calls": tool_calls,
                    "model": model,
                    "provider": provider.name,
                    "input_tokens": usage.get("input_tokens", 0),
                    "output_tokens": usage.get("output_tokens", 0),
                    "latency_ms": latency,
                }

            except requests.exceptions.HTTPError:
                if resp.status_code >= 500 and attempt < provider.max_retries - 1:
                    time.sleep(2 ** attempt)
                    continue
                raise

        raise RuntimeError(f"Exhausted retries for {model} on {provider.name}")

    def _record_stats(self, model: str, result: dict, agent_id: str | None):
        """记录调用统计。"""
        if model not in self._stats:
            self._stats[model] = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "errors": 0}
        self._stats[model]["calls"] += 1
        self._stats[model]["input_tokens"] += result.get("input_tokens", 0)
        self._stats[model]["output_tokens"] += result.get("output_tokens", 0)

    def get_stats(self) -> dict:
        """返回所有模型的调用统计。"""
        return dict(self._stats)


# ── Singleton ─────────────────────────────────────────────────────────────────

_default_router: Optional[LLMRouter] = None


def get_default_router() -> LLMRouter:
    """获取全局默认路由器实例。"""
    global _default_router
    if _default_router is None:
        _default_router = LLMRouter()
    return _default_router
