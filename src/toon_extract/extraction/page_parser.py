"""Per-page orchestration: detect tables via camelot, extract text via VLM."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Union

from ..config import ExtractionConfig
from ..models import BBox, PageContent, RawTableData, TextBlock
from .table_detector import detect_tables
from .text_extractor import extract_text_from_page

logger = logging.getLogger(__name__)


def parse_page(
    pdf_path: str | Path,
    page_num: int,
    page_width: float,
    page_height: float,
    config: ExtractionConfig,
) -> PageContent:
    """Parse a single PDF page: detect tables with camelot, extract text via VLM.

    Args:
        pdf_path: Path to the PDF file.
        page_num: Zero-based page index.
        page_width: Page width in PDF points.
        page_height: Page height in PDF points.
        config: Extraction configuration.

    Returns:
        PageContent with all blocks ordered top-to-bottom.
    """
    # Detect tables with camelot (lattice + stream)
    raw_tables = detect_tables(pdf_path, page_num, page_width, page_height, config)

    # Extract non-table text via VLM
    table_bboxes = [t.bbox for t in raw_tables]
    text_blocks = extract_text_from_page(
        pdf_path, page_num, table_bboxes, page_width, page_height, config,
    )

    # Merge and sort all blocks by vertical position
    all_blocks: list[Union[TextBlock, RawTableData]] = []
    all_blocks.extend(text_blocks)
    all_blocks.extend(raw_tables)
    all_blocks.sort(key=lambda b: b.bbox.top)

    return PageContent(
        page_num=page_num,
        page_width=page_width,
        page_height=page_height,
        blocks=all_blocks,
    )
