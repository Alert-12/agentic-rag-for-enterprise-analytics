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
    qwen_embedding_api_key: str = os.getenv(
        "QWEN_EMBEDDING_API_KEY",
        os.getenv("QWEN_EMBEDDING_MODEL_API_KEY", os.getenv("QWEN_API_KEY", "")),
    )
    qwen_embedding_base_url: str = os.getenv(
        "QWEN_EMBEDDING_BASE_URL",
        os.getenv("QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
    )
    qwen_embedding_model: str = os.getenv("QWEN_EMBEDDING_MODEL", "text-embedding-v4")
    qwen_vision_api_key: str = os.getenv("QWEN_VISION_API_KEY", os.getenv("QWEN_API_KEY", ""))
    qwen_vision_base_url: str = os.getenv(
        "QWEN_VISION_BASE_URL",
        os.getenv("QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
    )
    qwen_vision_model: str = os.getenv("QWEN_VISION_MODEL", "qwen-vl-plus")
    embedding_batch_size: int = int(os.getenv("EMBEDDING_BATCH_SIZE", "8"))
    qwen_enable_thinking: bool = os.getenv("QWEN_ENABLE_THINKING", "false").lower() == "true"
    qwen_timeout_seconds: float = float(os.getenv("QWEN_TIMEOUT_SECONDS", "60"))
    olist_data_dir: str = _resolve_path(os.getenv("OLIST_DATA_DIR", "./data"))
    docs_dir: str = _resolve_path(os.getenv("DOCS_DIR", "./knowledge_base/docs"))
    processed_data_dir: str = _resolve_path(os.getenv("PROCESSED_DATA_DIR", "./data/processed"))
    rag_index_dir: str = _resolve_path(os.getenv("RAG_INDEX_DIR", "./data/processed/rag"))
    rag_assets_dir: str = _resolve_path(os.getenv("RAG_ASSETS_DIR", "./data/processed/rag/assets"))
    rag_chunk_size: int = int(os.getenv("RAG_CHUNK_SIZE", "800"))
    rag_chunk_overlap: int = int(os.getenv("RAG_CHUNK_OVERLAP", "120"))
    rag_enable_vision: bool = os.getenv("RAG_ENABLE_VISION", "false").lower() == "true"
    rag_pdf_render_dpi: int = int(os.getenv("RAG_PDF_RENDER_DPI", "144"))
    rag_pdf_text_threshold: int = int(os.getenv("RAG_PDF_TEXT_THRESHOLD", "40"))
    rag_max_pdf_pages: int = int(os.getenv("RAG_MAX_PDF_PAGES", "100"))
    rag_max_image_bytes: int = int(os.getenv("RAG_MAX_IMAGE_BYTES", "20971520"))
    rag_vision_max_pixels: int = int(os.getenv("RAG_VISION_MAX_PIXELS", "2621440"))
    rag_ocr_languages: str = os.getenv("RAG_OCR_LANGUAGES", "chi_sim+eng")

    def validate(self) -> None:
        if not self.qwen_api_key:
            raise ValueError("Missing QWEN_API_KEY. Copy .env.example to .env and fill it.")

    def validate_embedding(self) -> None:
        if not self.qwen_embedding_api_key:
            raise ValueError("Missing QWEN_EMBEDDING_API_KEY. Copy .env.example to .env and fill it.")
        if not self.qwen_embedding_model:
            raise ValueError("Missing QWEN_EMBEDDING_MODEL.")

    def validate_vision(self) -> None:
        if not self.qwen_vision_api_key:
            raise ValueError("Missing QWEN_VISION_API_KEY or QWEN_API_KEY.")
        if not self.qwen_vision_model:
            raise ValueError("Missing QWEN_VISION_MODEL.")


settings = Settings()
