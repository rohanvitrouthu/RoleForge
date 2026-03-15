from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any

import httpx

from app.core.config import get_settings
from app.services.llm.types import LLMCallMeta


@dataclass
class LLMConfig:
    backend: str
    model: str
    max_output_tokens: int
    reasoning_effort: str
    timeout_sec: int

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class LLMClient:
    def call_json(self, messages: list[dict[str, str]], *, schema_name: str, schema: dict[str, Any]) -> tuple[dict[str, Any], LLMCallMeta]:
        raise NotImplementedError

    def call_text(self, messages: list[dict[str, str]]) -> tuple[str, LLMCallMeta]:
        raise NotImplementedError


class MockLLMClient(LLMClient):
    def __init__(self, config: LLMConfig) -> None:
        self.config = config

    def call_json(self, messages: list[dict[str, str]], *, schema_name: str, schema: dict[str, Any]) -> tuple[dict[str, Any], LLMCallMeta]:
        del schema
        content = "\n".join(message["content"] for message in messages if "content" in message)
        lines = [line.strip() for line in content.splitlines() if line.strip()]

        if schema_name == "requirements_payload":
            requirements = []
            for index, line in enumerate(lines[:6], start=1):
                if len(line.split()) >= 4:
                    requirements.append(
                        {
                            "rank": index,
                            "requirement": line[:180],
                            "proof_criteria": "Evidence in source PDFs",
                        }
                    )
            if not requirements:
                requirements = [
                    {"rank": 1, "requirement": "Match core technical skills from JD", "proof_criteria": "Skill appears in source documents"},
                    {"rank": 2, "requirement": "Highlight relevant project outcomes", "proof_criteria": "Project appears in portfolio source"},
                ]
            payload = {"requirements": requirements}
        elif schema_name == "customization_plan_payload":
            payload = {
                "focus_requirements": ["Match core technical skills from JD", "Highlight relevant project outcomes"],
                "summary_changes": {"objective": "Prioritize JD-aligned wording without unsupported claims"},
                "skills_reorder": ["Python", "SQL", "Cloud", "ETL"],
                "experience_edits": [{"target": "latest_role", "instruction": "Reword bullets to align with the strongest evidence"}],
                "projects_selected": ["Most relevant two projects based on JD terms"],
            }
        else:
            raise ValueError(f"unsupported mock schema: {schema_name}")

        return payload, LLMCallMeta(self.config.backend, self.config.model, 200, 150, 0.0)

    def call_text(self, messages: list[dict[str, str]]) -> tuple[str, LLMCallMeta]:
        content = "\n".join(message["content"] for message in messages if "content" in message)
        if "cover letter" in content.lower():
            markdown = """# Cover Letter

Dear Hiring Team,

I am excited to apply for this role. My background aligns with the strongest requirements in the job description, and the draft stays grounded in the source resume and project evidence.

Thank you for your time and consideration.
"""
        else:
            markdown = """# Tailored Resume Draft

## Summary
- Updated summary and skill ordering based on the job description.
- Experience bullets are rewritten only where evidence exists.
- No new companies, dates, or skills are added.

## Experience Highlights
- Grounded rewrite focused on the highest-priority requirements.
- Project evidence is referenced before introducing new wording.
"""
        return markdown, LLMCallMeta(self.config.backend, self.config.model, 700, 500, 0.0)


class OpenAILLMClient(LLMClient):
    def __init__(self, config: LLMConfig, base_url: str, api_key: str) -> None:
        if not api_key:
            raise ValueError("openai_api_key is not configured")

        self.config = config
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    def _responses_url(self) -> str:
        if self.base_url.endswith("/responses"):
            return self.base_url
        return f"{self.base_url}/responses"

    def _request(self, payload: dict[str, Any]) -> dict[str, Any]:
        headers = {
            "authorization": f"Bearer {self.api_key}",
            "content-type": "application/json",
        }
        with httpx.Client(timeout=self.config.timeout_sec) as client:
            response = client.post(self._responses_url(), headers=headers, json=payload)
            response.raise_for_status()
            return response.json()

    def _build_input(self, messages: list[dict[str, str]]) -> list[dict[str, Any]]:
        return [
            {
                "role": message["role"],
                "content": [{"type": "input_text", "text": message["content"]}],
            }
            for message in messages
        ]

    def _extract_text(self, data: dict[str, Any]) -> str:
        parts: list[str] = []
        for output in data.get("output") or []:
            for item in output.get("content") or []:
                if item.get("type") == "output_text" and item.get("text"):
                    parts.append(item["text"])
        text = "".join(parts).strip()
        if not text:
            raise ValueError("openai response returned empty text")
        return text

    def _usage_meta(self, data: dict[str, Any]) -> LLMCallMeta:
        usage = data.get("usage") or {}
        return LLMCallMeta(
            self.config.backend,
            self.config.model,
            int(usage.get("input_tokens") or 0),
            int(usage.get("output_tokens") or 0),
            0.0,
        )

    def _base_payload(self, messages: list[dict[str, str]]) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.config.model,
            "input": self._build_input(messages),
            "max_output_tokens": self.config.max_output_tokens,
        }
        if self.config.reasoning_effort:
            payload["reasoning"] = {"effort": self.config.reasoning_effort}
        return payload

    def call_json(self, messages: list[dict[str, str]], *, schema_name: str, schema: dict[str, Any]) -> tuple[dict[str, Any], LLMCallMeta]:
        payload = self._base_payload(messages)
        payload["text"] = {
            "format": {
                "type": "json_schema",
                "name": schema_name,
                "schema": schema,
                "strict": True,
            }
        }
        data = self._request(payload)
        text = self._extract_text(data)
        return json.loads(text), self._usage_meta(data)

    def call_text(self, messages: list[dict[str, str]]) -> tuple[str, LLMCallMeta]:
        data = self._request(self._base_payload(messages))
        return self._extract_text(data), self._usage_meta(data)


def resolve_llm_config(llm_config: dict[str, Any] | None = None) -> LLMConfig:
    settings = get_settings()
    llm_config = llm_config or {}
    return LLMConfig(
        backend=(llm_config.get("backend") or settings.default_llm_backend).lower().strip(),
        model=llm_config.get("model") or settings.default_llm_model,
        max_output_tokens=int(llm_config.get("max_output_tokens") or settings.llm_max_output_tokens),
        reasoning_effort=(llm_config.get("reasoning_effort") or settings.llm_reasoning_effort).lower().strip(),
        timeout_sec=settings.llm_timeout_sec,
    )


def get_provider(llm_config: dict[str, Any] | None = None) -> LLMClient:
    settings = get_settings()
    config = resolve_llm_config(llm_config)
    if config.backend == "mock":
        return MockLLMClient(config)
    if config.backend == "openai":
        return OpenAILLMClient(config, settings.openai_base_url, settings.openai_api_key)
    raise ValueError(f"unsupported llm backend: {config.backend}")
