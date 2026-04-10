"""Render PDF pages as images for VLM processing using pypdfium2."""

from __future__ import annotations

import base64
import io
import logging
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image

from ..models import BBox

logger = logging.getLogger(__name__)


def render_page(pdf_path: str | Path, page_num: int, dpi: int = 200) -> str:
    """Render a single PDF page to a base64-encoded PNG string.

    Args:
        pdf_path: Path to the PDF file.
        page_num: Zero-based page index.
        dpi: Resolution for rendering (default 200).

    Returns:
        Base64-encoded PNG image data.
    """
    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        page = pdf[page_num]
        scale = dpi / 72
        bitmap = page.render(scale=scale)
        pil_image = bitmap.to_pil()
        buf = io.BytesIO()
        pil_image.save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode()
    finally:
        pdf.close()


def render_region(
    pdf_path: str | Path,
    page_num: int,
    bbox: BBox,
    page_width: float,
    page_height: float,
    dpi: int = 200,
) -> str:
    """Render a specific region of a PDF page to a base64-encoded PNG.

    The bbox is in top-left-origin coordinates matching our BBox model.

    Args:
        pdf_path: Path to the PDF file.
        page_num: Zero-based page index.
        bbox: Region to render (top-left origin).
        page_width: Full page width in PDF points.
        page_height: Full page height in PDF points.
        dpi: Resolution for rendering.

    Returns:
        Base64-encoded PNG image data of the cropped region.
    """
    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        page = pdf[page_num]
        scale = dpi / 72
        bitmap = page.render(scale=scale)
        pil_image = bitmap.to_pil()

        # Convert bbox from PDF points to pixel coordinates
        left = int(bbox.x0 * scale)
        upper = int(bbox.top * scale)
        right = int(bbox.x1 * scale)
        lower = int(bbox.bottom * scale)

        # Clamp to image bounds
        left = max(0, left)
        upper = max(0, upper)
        right = min(pil_image.width, right)
        lower = min(pil_image.height, lower)

        cropped = pil_image.crop((left, upper, right, lower))
        buf = io.BytesIO()
        cropped.save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode()
    finally:
        pdf.close()


def get_page_dimensions(pdf_path: str | Path) -> list[tuple[float, float]]:
    """Get (width, height) for every page in a PDF.

    Returns:
        List of (width, height) tuples in PDF points, one per page.
    """
    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        dims: list[tuple[float, float]] = []
        for i in range(len(pdf)):
            page = pdf[i]
            dims.append((page.get_width(), page.get_height()))
        return dims
    finally:
        pdf.close()
