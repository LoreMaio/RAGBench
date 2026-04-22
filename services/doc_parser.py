"""Document parser — supports Markdown, plain text, and PDF."""
from __future__ import annotations

import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = [".md", ".txt", ".pdf"]


def parse_document(filename: str, raw_bytes: bytes) -> str:
    ext = Path(filename).suffix.lower()
    parser = _PARSERS.get(ext, _parse_text)
    try:
        return parser(raw_bytes)
    except Exception as exc:
        logger.warning("Failed to parse %s: %s", filename, exc)
        return raw_bytes.decode("utf-8", errors="replace")


def _parse_text(raw: bytes) -> str:
    return raw.decode("utf-8", errors="replace")


def _parse_markdown(raw: bytes) -> str:
    text = raw.decode("utf-8", errors="replace")
    return re.sub(r"<[^>]+>", "", text)


def _parse_pdf(raw: bytes) -> str:
    import io
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)
    except ImportError:
        raise RuntimeError("Installa pypdf per il supporto PDF: pip install pypdf")


_PARSERS = {
    ".md":  _parse_markdown,
    ".txt": _parse_text,
    ".pdf": _parse_pdf,
}
