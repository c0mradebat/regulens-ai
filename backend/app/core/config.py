"""Runtime configuration. Every external dependency is optional and has a local fallback."""
from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
DEV_SECRET = "dev-only-secret-change-me-please-32-bytes-min"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", ".env"), extra="ignore", env_ignore_empty=True
    )

    app_env: str = "development"  # development | production
    secret_key: str = DEV_SECRET
    access_token_minutes: int = 60 * 12
    demo_mode: bool = True
    cors_origins: str = "http://localhost:3000"

    storage_dir: Path = REPO_ROOT / "data" / "storage"
    data_dir: Path = REPO_ROOT / "data"
    database_url: str = ""
    redis_url: str = ""  # set -> Celery; empty -> in-process worker
    qdrant_url: str = ""  # set -> Qdrant server; empty -> embedded on-disk Qdrant
    neo4j_uri: str = ""  # set -> Neo4j; empty -> SQL graph store
    neo4j_user: str = "neo4j"
    neo4j_password: str = ""

    max_upload_mb: int = 40
    max_pages: int = 1500
    rate_limit_per_minute: int = 300
    login_rate_limit_per_minute: int = 15

    parser: str = "pymupdf"  # pymupdf | docling
    ocr_enabled: bool = True

    embedding_provider: str = "fastembed"  # fastembed | openai | hash
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    reranker: str = "fastembed"  # fastembed | none
    reranker_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"

    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_input_cost_per_mtok: float = 0.0
    llm_output_cost_per_mtok: float = 0.0

    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    http_user_agent: str = "regulens-research-client/0.1"
    sec_user_agent: str = ""  # SEC requires a contact; the operator must opt in explicitly

    @model_validator(mode="after")
    def _finalize(self):
        self.storage_dir = Path(self.storage_dir)
        self.data_dir = Path(self.data_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        if not self.database_url:
            self.database_url = f"sqlite:///{self.storage_dir / 'regulens.db'}"
        if self.app_env == "production" and self.secret_key == DEV_SECRET:
            raise ValueError("SECRET_KEY must be set when APP_ENV=production")
        return self

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_model and (self.llm_api_key or self.llm_base_url))


@lru_cache
def get_settings() -> Settings:
    return Settings()
