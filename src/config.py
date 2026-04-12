import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _resolve_path(path_str: str) -> str:
    path = Path(path_str)
    if path.is_absolute():
        return str(path)
    return str((PROJECT_ROOT / path).resolve())


@dataclass
class Settings:
    qwen_api_key: str = os.getenv("QWEN_API_KEY", "")
    qwen_base_url: str = os.getenv(
        "QWEN_BASE_URL",
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
    )
    qwen_model: str = os.getenv("QWEN_MODEL", "qwen-plus")
    qwen_enable_thinking: bool = os.getenv("QWEN_ENABLE_THINKING", "false").lower() == "true"
    qwen_timeout_seconds: float = float(os.getenv("QWEN_TIMEOUT_SECONDS", "60"))
    olist_data_dir: str = _resolve_path(os.getenv("OLIST_DATA_DIR", "./data"))
    docs_dir: str = _resolve_path(os.getenv("DOCS_DIR", "./knowledge_base/docs"))
    processed_data_dir: str = _resolve_path(os.getenv("PROCESSED_DATA_DIR", "./data/processed"))
    rag_index_dir: str = _resolve_path(os.getenv("RAG_INDEX_DIR", "./data/processed/rag"))

    def validate(self) -> None:
        if not self.qwen_api_key:
            raise ValueError("Missing QWEN_API_KEY. Copy .env.example to .env and fill it.")


settings = Settings()
