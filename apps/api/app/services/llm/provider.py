from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from app.core.config import get_settings
from app.services.llm.types import LLMCallMeta


class LLMProvider:
    def call_planner(self, messages: list[dict[str, str]], tools: list[dict[str, Any]] | None = None) -> tuple[dict[str, Any], LLMCallMeta]:
        raise NotImplementedError

    def call_writer(self, messages: list[dict[str, str]]) -> tuple[str, LLMCallMeta]:
        raise NotImplementedError


class RoleProvider(Protocol):
    backend: str
    model: str

    def call(self, messages: list[dict[str, str]], tools: list[dict[str, Any]] | None = None) -> tuple[Any, LLMCallMeta]:
        ...


@dataclass
class RoleConfig:
    backend: str
    model: str
    temperature: float
    max_tokens: int
    timeout_sec: int


class MockPlannerRole:
    def __init__(self, config: RoleConfig) -> None:
        self.backend = config.backend
        self.model = config.model

    def call(self, messages: list[dict[str, str]], tools: list[dict[str, Any]] | None = None) -> tuple[dict[str, Any], LLMCallMeta]:
        content = "\n".join(m["content"] for m in messages if "content" in m)
        lines = [line.strip() for line in content.splitlines() if line.strip()]
        requirements = []
        for i, line in enumerate(lines[:6], start=1):
            if len(line.split()) >= 4:
                requirements.append({"rank": i, "requirement": line[:180], "proof_criteria": "Evidence in source PDFs"})
        if not requirements:
            requirements = [
                {"rank": 1, "requirement": "Match core technical skills from JD", "proof_criteria": "Skill appears in resume or portfolio"},
                {"rank": 2, "requirement": "Highlight relevant project outcomes", "proof_criteria": "Project appears in portfolio PDF"},
            ]
        payload = {
            "requirements": requirements,
            "focus_requirements": [r["requirement"] for r in requirements[:4]],
            "summary_changes": {"objective": "Prioritize JD-aligned wording without new claims"},
            "skills_reorder": ["Python", "SQL", "Cloud", "ETL"],
            "experience_edits": [{"target": "latest_role", "instruction": "Reword bullets to align with requirements"}],
            "projects_selected": ["Most relevant two projects based on JD terms"],
        }
        meta = LLMCallMeta(self.backend, self.model, 200, 150, 0.0)
        return payload, meta


class MockWriterRole:
    def __init__(self, config: RoleConfig) -> None:
        self.backend = config.backend
        self.model = config.model

    def call(self, messages: list[dict[str, str]], tools: list[dict[str, Any]] | None = None) -> tuple[str, LLMCallMeta]:
        markdown = """# Tailored Resume Draft

## Summary
- Updated summary and skill ordering based on the job description.
- Experience bullets are rewritten only where evidence exists.
- No new companies, dates, or skills are added.

## Experience Highlights
- Grounded rewrite focused on the highest-priority requirements.
- Project evidence is referenced before introducing new wording.
"""
        meta = LLMCallMeta(self.backend, self.model, 700, 500, 0.0)
        return markdown, meta


class OllamaPlannerRole:
    def __init__(self, config: RoleConfig, base_url: str) -> None:
        self.backend = config.backend
        self.model = config.model
        self.temperature = config.temperature
        self.max_tokens = config.max_tokens
        self.timeout_sec = config.timeout_sec
        self.base_url = base_url.rstrip("/")

    def call(self, messages: list[dict[str, str]], tools: list[dict[str, Any]] | None = None) -> tuple[dict[str, Any], LLMCallMeta]:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "format": "json",
            "options": {
                "temperature": self.temperature,
                "num_predict": self.max_tokens,
            },
        }
        with httpx.Client(timeout=self.timeout_sec) as client:
            response = client.post(f"{self.base_url}/api/chat", json=payload)
            response.raise_for_status()
            data = response.json()

        raw = ((data.get("message") or {}).get("content") or "").strip()
        if not raw:
            raise ValueError("ollama planner returned empty content")

        parsed = json.loads(raw)
        prompt_eval_count = int(data.get("prompt_eval_count") or 0)
        eval_count = int(data.get("eval_count") or 0)
        return parsed, LLMCallMeta(self.backend, self.model, prompt_eval_count, eval_count, 0.0)


class AnthropicWriterRole:
    def __init__(self, config: RoleConfig, base_url: str, api_key: str) -> None:
        self.backend = config.backend
        self.model = config.model
        self.temperature = config.temperature
        self.max_tokens = config.max_tokens
        self.timeout_sec = config.timeout_sec
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    def call(self, messages: list[dict[str, str]], tools: list[dict[str, Any]] | None = None) -> tuple[str, LLMCallMeta]:
        if not self.api_key:
            raise ValueError("anthropic_api_key is not configured")

        system_parts = [m["content"] for m in messages if m.get("role") == "system"]
        user_messages = [{"role": m["role"], "content": m["content"]} for m in messages if m.get("role") != "system"]
        payload = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "system": "\n\n".join(system_parts).strip(),
            "messages": user_messages,
        }
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        with httpx.Client(timeout=self.timeout_sec) as client:
            response = client.post(f"{self.base_url}/v1/messages", headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()

        content_blocks = data.get("content") or []
        text = "".join(block.get("text", "") for block in content_blocks if block.get("type") == "text").strip()
        if not text:
            raise ValueError("anthropic writer returned empty content")

        usage = data.get("usage") or {}
        return text, LLMCallMeta(
            self.backend,
            self.model,
            int(usage.get("input_tokens") or 0),
            int(usage.get("output_tokens") or 0),
            0.0,
        )


class CompositeLLMProvider(LLMProvider):
    def __init__(self, planner: RoleProvider, writer: RoleProvider) -> None:
        self.planner = planner
        self.writer = writer

    def call_planner(self, messages: list[dict[str, str]], tools: list[dict[str, Any]] | None = None) -> tuple[dict[str, Any], LLMCallMeta]:
        payload, meta = self.planner.call(messages, tools)
        if not isinstance(payload, dict):
            raise ValueError("planner response must be a dict")
        return payload, meta

    def call_writer(self, messages: list[dict[str, str]]) -> tuple[str, LLMCallMeta]:
        payload, meta = self.writer.call(messages)
        if not isinstance(payload, str):
            raise ValueError("writer response must be a string")
        return payload, meta


def _planner_config(llm_config: dict[str, Any], settings) -> RoleConfig:
    return RoleConfig(
        backend=(llm_config.get("planner_backend") or settings.default_planner_backend).lower().strip(),
        model=llm_config.get("planner_model") or settings.default_planner_model,
        temperature=float(llm_config.get("planner_temperature") or settings.planner_temperature),
        max_tokens=int(llm_config.get("planner_max_tokens") or settings.planner_max_tokens),
        timeout_sec=settings.planner_timeout_sec,
    )


def _writer_config(llm_config: dict[str, Any], settings) -> RoleConfig:
    return RoleConfig(
        backend=(llm_config.get("writer_backend") or settings.default_writer_backend).lower().strip(),
        model=llm_config.get("writer_model") or settings.default_writer_model,
        temperature=float(llm_config.get("writer_temperature") or settings.writer_temperature),
        max_tokens=int(llm_config.get("writer_max_tokens") or settings.writer_max_tokens),
        timeout_sec=settings.writer_timeout_sec,
    )


def _build_planner(config: RoleConfig, settings) -> RoleProvider:
    if config.backend == "mock":
        return MockPlannerRole(config)
    if config.backend == "ollama":
        return OllamaPlannerRole(config, settings.ollama_base_url)
    raise ValueError(f"unsupported planner backend: {config.backend}")


def _build_writer(config: RoleConfig, settings) -> RoleProvider:
    if config.backend == "mock":
        return MockWriterRole(config)
    if config.backend == "anthropic":
        return AnthropicWriterRole(config, settings.anthropic_base_url, settings.anthropic_api_key)
    raise ValueError(f"unsupported writer backend: {config.backend}")


def get_provider(llm_config: dict | None = None) -> LLMProvider:
    settings = get_settings()
    llm_config = llm_config or {}

    planner_config = _planner_config(llm_config, settings)
    writer_config = _writer_config(llm_config, settings)
    planner = _build_planner(planner_config, settings)
    writer = _build_writer(writer_config, settings)
    return CompositeLLMProvider(planner, writer)
