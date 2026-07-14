from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from src.config import settings


def tesseract_available() -> bool:
    return shutil.which("tesseract") is not None


def extract_text_with_tesseract(
    image_path: str | Path,
    *,
    languages: str | None = None,
    timeout_seconds: float | None = None,
) -> str | None:
    executable = shutil.which("tesseract")
    if executable is None:
        return None
    command = [
        executable,
        str(Path(image_path)),
        "stdout",
        "-l",
        languages or settings.rag_ocr_languages,
        "--psm",
        "6",
    ]
    try:
        completed = subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            timeout=timeout_seconds or settings.qwen_timeout_seconds,
        )
    except (subprocess.SubprocessError, OSError):
        return None
    text = completed.stdout.strip()
    return text or None
