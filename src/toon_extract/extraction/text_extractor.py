"""Extract non-table text from PDF pages using VLM.

Sends full page images to a vision model with table regions marked
for exclusion. Returns markdown-formatted text blocks.
"""

from __future__ import annotations

import logging
from pathlib import Path

from ..config import ExtractionConfig
from ..llm_client import call_vlm
from ..models import BBox, TextBlock
from .page_renderer import render_page
from ..formatting.markdown_formatter import clean_vlm_markdown, split_into_blocks

logger = logging.getLogger(__name__)

VLM_TEXT_SYSTEM = """\
You are a precise document text extractor. Given an image of a document page,
extract ALL non-table text content and format it as clean Markdown.

Rules:
- Preserve headings (use # for main headings, ## for sub-headings, etc.)
- Preserve paragraph breaks as blank lines
- Preserve bullet/numbered lists using Markdown list syntax
- Preserve bold/italic emphasis where visible
- Extract captions, footnotes, headers, and footers
- Do NOT extract any content that is inside a table — tables are handled separately
- Do NOT wrap your output in code fences or markdown fences
- If the region contains no extractable text, respond with exactly: EMPTY
- Maintain the reading order as it appears on the page
- Do not add any commentary or explanation — only the extracted text"""

VLM_TEXT_USER = """\
Extract all non-table text from this document page as Markdown.

{table_exclusion}

Extract ONLY the text outside table regions, in reading order.
Respond with the markdown text only, no wrapping."""


def _subtract_regions(
    page_bbox: BBox,
    exclude: list[BBox],
    page_width: float,
) -> list[BBox]:
    """Split the page vertically around excluded table bboxes.

    Returns horizontal-strip BBoxes that do not overlap any table.
    Strips narrower than 2pt are discarded.
    """
    sorted_ex = sorted(exclude, key=lambda b: b.top)
    strips: list[BBox] = []
    cursor = page_bbox.top

    for ex in sorted_ex:
        if ex.top > cursor + 2:
            strips.append(BBox(x0=0, top=cursor, x1=page_width, bottom=ex.top))
        cursor = max(cursor, ex.bottom)

    if page_bbox.bottom > cursor + 2:
        strips.append(BBox(x0=0, top=cursor, x1=page_width, bottom=page_bbox.bottom))

    return strips


def extract_text_from_page(
    pdf_path: str | Path,
    page_num: int,
    table_bboxes: list[BBox],
    page_width: float,
    page_height: float,
    config: ExtractionConfig,
) -> list[TextBlock]:
    """Extract non-table text from a page via VLM.

    Sends the full page image to the VLM with table regions described
    for exclusion. Returns TextBlock objects with markdown content.

    Args:
        pdf_path: Path to the PDF file.
        page_num: Zero-based page index.
        table_bboxes: Bounding boxes of detected tables to exclude.
        page_width: Page width in PDF points.
        page_height: Page height in PDF points.
        config: Extraction configuration.

    Returns:
        List of TextBlock objects containing markdown text.
    """
    # Render full page for VLM
    image_b64 = render_page(pdf_path, page_num, config.page_dpi)

    # Build table exclusion description
    if table_bboxes:
        lines = ["The following regions contain tables and must be SKIPPED:"]
        for i, bbox in enumerate(table_bboxes):
            lines.append(
                f"- Table {i + 1}: top={bbox.top:.0f}pt, left={bbox.x0:.0f}pt, "
                f"bottom={bbox.bottom:.0f}pt, right={bbox.x1:.0f}pt"
            )
        table_exclusion = "\n".join(lines)
    else:
        table_exclusion = "There are no tables on this page — extract all visible text."

    user_msg = VLM_TEXT_USER.format(table_exclusion=table_exclusion)

    raw_text = call_vlm(VLM_TEXT_SYSTEM, user_msg, image_b64, config)

    if not raw_text or raw_text.strip() == "EMPTY" or not raw_text.strip():
        logger.debug("Page %d: no text extracted by VLM", page_num)
        return []

    # Clean up VLM output
    cleaned = clean_vlm_markdown(raw_text)
    if not cleaned:
        return []

    # Split into blocks with approximate bboxes
    page_bbox = BBox(x0=0, top=0, x1=page_width, bottom=page_height)
    text_strips = _subtract_regions(page_bbox, table_bboxes, page_width)
    blocks = split_into_blocks(cleaned, page_num, text_strips)

    logger.debug("Page %d: extracted %d text block(s) via VLM", page_num, len(blocks))
    return blocks
