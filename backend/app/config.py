from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # MongoDB Atlas connection string. Use "mongomock://" to run fully in-memory (dev/testing only).
    mongodb_uri: str = "mongomock://"
    mongodb_db: str = "cartly"

    jwt_secret: str = "change-me-in-production"
    jwt_expire_minutes: int = 60 * 24

    groq_api_key: str = ""
    # Small, fast model decides which agent handles the message.
    router_model: str = "openai/gpt-oss-20b"
    # Larger model runs the specialist agents (tool calling).
    agent_model: str = "openai/gpt-oss-120b"
    reasoning_effort: str = "low"

    support_docs_dir: Path = PROJECT_DIR / "support_docs"
    rag_cache_dir: Path = BACKEND_DIR / ".rag_cache"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    # Embeddings (fastembed/onnx) need ~400MB+ RAM; off by default so 512MB hosts (Render free) work.
    enable_embeddings: bool = False

    # Show OTPs as a simulated SMS in the UI (no real SMS gateway). Turn off in production.
    dev_mode: bool = True
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,https://cartly-agentic-chatbot.netlify.app"


@lru_cache
def get_settings() -> Settings:
    return Settings()
