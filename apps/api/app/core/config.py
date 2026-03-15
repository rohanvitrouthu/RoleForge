from functools import lru_cache
import json
from typing import Annotated
from typing import Any

from pydantic import Field
from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = Field(default="postgresql+psycopg://postgres:postgres@localhost:5432/autojobapply")
    artifacts_root: str = Field(default="./artifacts")
    ingest_token: str = Field(default="dev-ingest-token")
    log_level: str = Field(default="INFO")
    api_cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:3000"])

    default_planner_backend: str = Field(default="ollama")
    default_writer_backend: str = Field(default="anthropic")
    default_planner_model: str = Field(default="qwen2.5:7b-instruct")
    default_writer_model: str = Field(default="claude-3-5-sonnet-latest")
    planner_temperature: float = Field(default=0.1)
    writer_temperature: float = Field(default=0.2)
    planner_max_tokens: int = Field(default=1200)
    writer_max_tokens: int = Field(default=3200)
    planner_timeout_sec: int = Field(default=90)
    writer_timeout_sec: int = Field(default=120)
    ollama_base_url: str = Field(default="http://127.0.0.1:11434")
    anthropic_base_url: str = Field(default="https://api.anthropic.com")
    anthropic_api_key: str = Field(default="")

    jd_max_chars: int = Field(default=25000)
    retrieval_backend: str = Field(default="keyword")
    embedding_dim: int = Field(default=256)
    semantic_min_similarity: float = Field(default=0.05)
    run_execution_backend: str = Field(default="background")
    redis_url: str = Field(default="redis://localhost:6379/0")
    rq_queue_name: str = Field(default="runs")
    rq_job_timeout_sec: int = Field(default=1800)
    rq_enqueue_fail_open: bool = Field(default=True)
    tex_compile_backend: str = Field(default="local")
    tex_compile_timeout_sec: int = Field(default=60)
    tex_compile_docker_image: str = Field(default="ghcr.io/xu-cheng/texlive-full:latest")
    tex_compile_docker_cpus: str = Field(default="1.0")
    tex_compile_docker_memory: str = Field(default="1024m")
    tex_compile_docker_pids_limit: int = Field(default=256)
    ats_min_output_chars: int = Field(default=200)
    ats_min_word_count: int = Field(default=40)
    ats_min_keyword_coverage: float = Field(default=0.35)
    pdf_render_backend: str = Field(default="builtin")

    @field_validator("api_cors_origins", mode="before")
    @classmethod
    def _parse_api_cors_origins(cls, value: Any) -> list[str]:
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, list):
                        return [str(v).strip() for v in parsed if str(v).strip()]
                except json.JSONDecodeError:
                    pass
            return [part.strip() for part in raw.split(",") if part.strip()]
        return ["http://localhost:3000"]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
