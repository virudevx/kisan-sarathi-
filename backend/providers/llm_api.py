"""Live tool-calling LLMProvider implementations for Anthropic Claude, OpenAI, and Groq."""

import json
import os
from typing import Any

import httpx

from app.config import settings
from providers.base import LLMProvider, LLMResponse, ToolCall


class LLMProviderError(RuntimeError):
    """Raised when a remote LLM API request fails."""


class AnthropicLLMProvider(LLMProvider):
    """Anthropic Messages API adapter with tool-use support."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.api_key = (
            api_key
            if api_key is not None
            else os.getenv("ANTHROPIC_API_KEY", settings.ANTHROPIC_API_KEY)
        ).strip()
        self.model = model or os.getenv("ANTHROPIC_MODEL", settings.ANTHROPIC_MODEL)
        self.timeout_seconds = timeout_seconds or float(
            os.getenv("LLM_TIMEOUT_SECONDS", settings.LLM_TIMEOUT_SECONDS)
        )
        self.endpoint = "https://api.anthropic.com/v1/messages"
        self._client = http_client

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        system: str | None = None,
    ) -> LLMResponse:
        if not self.api_key:
            raise LLMProviderError("ANTHROPIC_API_KEY is not configured")

        formatted_msgs = [
            {
                "role": "assistant" if m.get("role") == "assistant" else "user",
                "content": str(m.get("content", "")),
            }
            for m in messages
            if m.get("role") != "system"
        ]
        payload: dict[str, Any] = {
            "model": self.model,
            "max_tokens": 512,
            "messages": formatted_msgs,
        }
        if system:
            payload["system"] = system
        if tools:
            payload["tools"] = [
                {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "input_schema": t.get("parameters", {"type": "object", "properties": {}}),
                }
                for t in tools
            ]

        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

        if self._client is not None:
            resp = self._client.post(self.endpoint, headers=headers, json=payload, timeout=self.timeout_seconds)
        else:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(self.endpoint, headers=headers, json=payload)

        try:
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise LLMProviderError(f"Anthropic API error: {exc}") from exc

        data = resp.json()
        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []
        for block in data.get("content", []):
            if block.get("type") == "text":
                text_parts.append(str(block.get("text", "")))
            elif block.get("type") == "tool_use":
                tool_calls.append(
                    ToolCall(
                        id=str(block.get("id", "")),
                        name=str(block.get("name", "")),
                        arguments=dict(block.get("input") or {}),
                    )
                )

        return LLMResponse(text=" ".join(text_parts).strip(), tool_calls=tool_calls, raw=data)


class OpenAICompatibleLLMProvider(LLMProvider):
    """OpenAI / Groq Chat Completions API adapter with function tool calling."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str = "https://api.openai.com/v1",
        model: str = "gpt-4o-mini",
        timeout_seconds: float | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds or float(
            os.getenv("LLM_TIMEOUT_SECONDS", settings.LLM_TIMEOUT_SECONDS)
        )
        self._client = http_client

    @classmethod
    def for_openai(cls) -> "OpenAICompatibleLLMProvider":
        return cls(
            api_key=os.getenv("OPENAI_API_KEY", settings.OPENAI_API_KEY),
            base_url="https://api.openai.com/v1",
            model=os.getenv("OPENAI_LLM_MODEL", settings.OPENAI_LLM_MODEL),
        )

    @classmethod
    def for_groq(cls) -> "OpenAICompatibleLLMProvider":
        return cls(
            api_key=os.getenv("GROQ_API_KEY", settings.GROQ_API_KEY),
            base_url="https://api.groq.com/openai/v1",
            model=os.getenv("GROQ_LLM_MODEL", settings.GROQ_LLM_MODEL),
        )

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        system: str | None = None,
    ) -> LLMResponse:
        if not self.api_key:
            raise LLMProviderError("OpenAI/Groq LLM API key is not configured")

        formatted_msgs: list[dict[str, Any]] = []
        if system:
            formatted_msgs.append({"role": "system", "content": system})
        for m in messages:
            role = m.get("role", "user")
            if role == "farmer":
                role = "user"
            formatted_msgs.append({"role": role, "content": str(m.get("content", ""))})

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": formatted_msgs,
            "temperature": 0.2,
        }
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t["name"],
                        "description": t.get("description", ""),
                        "parameters": t.get("parameters", {"type": "object", "properties": {}}),
                    },
                }
                for t in tools
            ]
            payload["tool_choice"] = "auto"

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        url = f"{self.base_url}/chat/completions"

        if self._client is not None:
            resp = self._client.post(url, headers=headers, json=payload, timeout=self.timeout_seconds)
        else:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(url, headers=headers, json=payload)

        try:
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise LLMProviderError(f"OpenAI-compatible LLM error: {exc}") from exc

        data = resp.json()
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        text = str(msg.get("content") or "").strip()

        tool_calls: list[ToolCall] = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments") or "{}"
            try:
                parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            except json.JSONDecodeError:
                parsed_args = {}
            tool_calls.append(
                ToolCall(
                    id=str(tc.get("id", "")),
                    name=str(fn.get("name", "")),
                    arguments=parsed_args,
                )
            )

        return LLMResponse(text=text, tool_calls=tool_calls, raw=data)
