from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # SQLite works out of the box. Point this at Postgres (with pgvector) for real use.
    database_url: str = f"sqlite:///{BASE_DIR / 'data' / 'docintel.db'}"

    # If set, jobs go to Redis and run in a separate `rq worker` process.
    # If empty, jobs run in a thread pool inside the API process.
    redis_url: str = ""
    local_workers: int = 2

    upload_dir: Path = BASE_DIR / "data" / "uploads"
    max_upload_mb: int = 50
    max_files_per_request: int = 50

    # Optional. When set, every request must send it in the X-API-Key header.
    api_key: str = ""
    # Shows a "Reset demo" button that deletes every document. Off by default; only for demos.
    allow_reset: bool = False
    cors_origins: str = "http://localhost:3000"

    # Extraction: "gemini", "openai" or "none" (rules only).
    llm_provider: str = "none"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    llm_timeout_s: int = 60
    # Free API tiers allow only a few requests a minute. 0 means no limit.
    llm_requests_per_minute: int = 0

    # "fastembed" downloads a small local model on first use. "hash" needs nothing.
    embedding_backend: str = "fastembed"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dim: int = 384
    model_cache_dir: Path = BASE_DIR / "data" / "models"

    # A PDF page with fewer characters than this is treated as scanned and sent to OCR.
    min_text_chars_per_page: int = 40
    ocr_dpi: int = 200

    # Amount differences up to this are treated as rounding, not errors.
    money_tolerance: float = 0.02


settings = Settings()
