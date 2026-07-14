from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from src.config import settings
from src.rag.document_models import file_sha256


def _render_with_pdfium(source_path: Path, page_number: int, output_path: Path, dpi: int) -> Path:
    try:
        import pypdfium2
    except ModuleNotFoundError as exc:
        raise ModuleNotFoundError(
            "PDF rendering requires either a working pdftoppm executable or pypdfium2."
        ) from exc
    document = pypdfium2.PdfDocument(source_path)
    try:
        page = document[page_number - 1]
        bitmap = page.render(scale=dpi / 72.0)
        try:
            bitmap.to_pil().save(output_path, format="PNG")
        finally:
            bitmap.close()
            page.close()
    finally:
        document.close()
    return output_path


def render_pdf_page(
    pdf_path: str | Path,
    page_number: int,
    *,
    output_dir: str | Path | None = None,
    dpi: int | None = None,
) -> Path:
    source_path = Path(pdf_path)
    doc_id = file_sha256(source_path)
    page_dir = Path(output_dir or settings.rag_assets_dir) / doc_id / "pages"
    page_dir.mkdir(parents=True, exist_ok=True)
    output_path = page_dir / f"page_{page_number:04d}.png"
    if output_path.exists():
        return output_path

    output_prefix = page_dir / f".page_{page_number:04d}"
    effective_dpi = dpi or settings.rag_pdf_render_dpi
    executable = shutil.which("pdftoppm")
    is_runtime_override = executable is not None and "/override/" in executable
    if executable is not None and not is_runtime_override:
        command = [
            executable,
            "-f",
            str(page_number),
            "-l",
            str(page_number),
            "-singlefile",
            "-png",
            "-r",
            str(effective_dpi),
            str(source_path),
            str(output_prefix),
        ]
        try:
            subprocess.run(
                command,
                check=True,
                capture_output=True,
                timeout=min(15.0, settings.qwen_timeout_seconds),
            )
            generated = Path(str(output_prefix) + ".png")
            generated.replace(output_path)
            return output_path
        except (subprocess.SubprocessError, OSError):
            pass
    return _render_with_pdfium(source_path, page_number, output_path, effective_dpi)
