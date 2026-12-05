"""Modular LLM provider interface.

Provider keys are read from the environment only. No prompt, question, key or
answer is written to logs by this module.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import httpx

from .config import LLMConfig, ProviderConfig


class LLMError(RuntimeError):
    pass


@dataclass
class LLMClient:
    config: LLMConfig

    @property
    def provider(self) -> str:
        return self.config.provider

    @property
    def model(self) -> str:
        return self.config.model

    @property
    def provider_config(self) -> ProviderConfig:
        try:
            return self.config.providers[self.provider]
        except KeyError as exc:
            raise LLMError(f"Unsupported LLM provider: {self.provider}") from exc

    def api_key(self) -> str:
        return os.getenv(self.provider_config.api_key_env, "").strip()

    def is_configured(self) -> bool:
        return bool(self.api_key() and self.model)

    def _system_prompt(self) -> str:
        return (
            "You are the Axis MF Assistant, a facts-only assistant for four Axis Mutual Fund "
            "Direct Plan - Growth schemes. Use only the supplied official evidence. Do not add "
            "facts, advice, recommendations, opinions, return comparisons or predictions. Do not "
            "include URLs, citations, markdown links or a disclaimer; the application adds those. "
            "Write at most three sentences. Keep every number, date, percentage, scheme and plan "
            "exactly as stated in the evidence. If the evidence is insufficient, say the "
            "information is unavailable in the current knowledge base."
        )

    def _user_prompt(self, question: str, evidence: str) -> str:
        return (
            f"Official evidence:\n{evidence}\n\n"
            f"User question:\n{question}\n\n"
            "Write a concise factual answer using only the evidence above. "
            "Do not give investment advice. Do not include a source link."
        )

    def generate(self, question: str, evidence: str) -> str:
        if not self.is_configured():
            raise LLMError("The configured LLM provider has no API key")
        style = self.provider_config.style
        if style == "openai":
            return self._generate_openai(question, evidence)
        if style == "gemini":
            return self._generate_gemini(question, evidence)
        if style == "anthropic":
            return self._generate_anthropic(question, evidence)
        raise LLMError(f"Unsupported provider style: {style}")

    def _generate_openai(self, question: str, evidence: str) -> str:
        config = self.provider_config
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": self._system_prompt()},
                {"role": "user", "content": self._user_prompt(question, evidence)},
            ],
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key()}",
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(timeout=self.config.timeout_seconds) as client:
                response = client.post(f"{config.base_url}/chat/completions", json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
            return str(data["choices"][0]["message"]["content"]).strip()
        except Exception as exc:
            raise LLMError(f"{self.provider} generation failed: {type(exc).__name__}") from exc

    def _generate_gemini(self, question: str, evidence: str) -> str:
        config = self.provider_config
        payload = {
            "systemInstruction": {"parts": [{"text": self._system_prompt()}]},
            "contents": [{"role": "user", "parts": [{"text": self._user_prompt(question, evidence)}]}],
            "generationConfig": {
                "temperature": self.config.temperature,
                "maxOutputTokens": self.config.max_tokens,
            },
        }
        try:
            with httpx.Client(timeout=self.config.timeout_seconds) as client:
                response = client.post(
                    f"{config.base_url}/models/{self.model}:generateContent",
                    params={"key": self.api_key()},
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
            return str(data["candidates"][0]["content"]["parts"][0]["text"]).strip()
        except Exception as exc:
            raise LLMError(f"gemini generation failed: {type(exc).__name__}") from exc

    def _generate_anthropic(self, question: str, evidence: str) -> str:
        config = self.provider_config
        payload = {
            "model": self.model,
            "max_tokens": self.config.max_tokens,
            "temperature": self.config.temperature,
            "system": self._system_prompt(),
            "messages": [{"role": "user", "content": self._user_prompt(question, evidence)}],
        }
        headers = {
            "x-api-key": self.api_key(),
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(timeout=self.config.timeout_seconds) as client:
                response = client.post(f"{config.base_url}/messages", json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
            return str(data["content"][0]["text"]).strip()
        except Exception as exc:
            raise LLMError(f"anthropic generation failed: {type(exc).__name__}") from exc
