"""Per-page orchestration: detect tables, extract text, clean borders."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Union

from ..config import ExtractionConfig
from ..models import BBox, PageContent, RawTableData, TextBlock
from .table_detector import detect_tables
from .text_extractor import extract_text_blocks

if TYPE_CHECKING:
    import pdfplumber.page

logger = logging.getLogger(__name__)


def _filter_border_lines(page: pdfplumber.page.Page, margin: float) -> pdfplumber.page.Page:
    """Remove line/rect objects that sit on the page border (repeated decorations).

    Returns the same page object with filtered edges so table detection
    ignores full-page border lines.
    """
    pw = float(page.width)
    ph = float(page.height)

    def is_border_edge(obj: dict) -> bool:
        x0 = float(obj.get("x0", 0))
        top = float(obj.get("top", 0))
        x1 = float(obj.get("x1", 0))
        bottom = float(obj.get("bottom", 0))

        # Horizontal line spanning near-full width at top or bottom
        if abs(x1 - x0) > pw * 0.8:
            if top < margin or bottom > ph - margin:
                return True
        # Vertical line spanning near-full height at left or right
        if abs(bottom - top) > ph * 0.8:
            if x0 < margin or x1 > pw - margin:
                return True
        return False

    # Filter edges from the page's line and rect collections
    filtered_lines = [l for l in page.lines if not is_border_edge(l)]
    filtered_rects = [r for r in page.rects if not is_border_edge(r)]

    # Use debug_tablefinder-friendly approach: create a filtered page
    # by overriding the objects pdfplumber considers.
    # pdfplumber pages are not easily mutable, so we use .filter()
    keep_objs = set()
    for obj in page.objects.get("line", []):
        if not is_border_edge(obj):
            keep_objs.add(id(obj))
    for obj in page.objects.get("rect", []):
        if not is_border_edge(obj):
            keep_objs.add(id(obj))

    def keep(obj: dict) -> bool:
        obj_type = obj.get("object_type", "")
        if obj_type in ("line", "rect"):
            return id(obj) in keep_objs
        return True

    return page.filter(keep)


def parse_page(
    page: pdfplumber.page.Page,
    page_num: int,
    config: ExtractionConfig,
) -> PageContent:
    """Parse a single PDF page: detect tables, extract surrounding text.

    Returns a PageContent with blocks ordered top-to-bottom.
    """
    page_width = float(page.width)
    page_height = float(page.height)

    # Clean page borders before table detection
    filtered_page = _filter_border_lines(page, config.border_line_margin)

    # Detect tables
    raw_tables = detect_tables(
        filtered_page,
        page_num,
        snap_tolerance=config.table_snap_tolerance,
        join_tolerance=config.table_join_tolerance,
    )

    # Extract text from non-table regions (use original page for text)
    table_bboxes = [t.bbox for t in raw_tables]
    text_blocks = extract_text_blocks(page, page_num, table_bboxes)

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
