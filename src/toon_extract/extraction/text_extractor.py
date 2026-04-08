"""Extract non-table text from a page, preserving reading order."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from ..models import BBox, TextBlock

if TYPE_CHECKING:
    import pdfplumber.page

logger = logging.getLogger(__name__)


def _subtract_regions(
    page_bbox: BBox,
    exclude: list[BBox],
    page_width: float,
) -> list[BBox]:
    """Split the page vertically around excluded table bboxes.

    Returns a list of horizontal-strip BBoxes that do not overlap any table.
    Strips narrower than 2pt are discarded.
    """
    # Sort exclusions by top coordinate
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


def extract_text_blocks(
    page: pdfplumber.page.Page,
    page_num: int,
    table_bboxes: list[BBox],
) -> list[TextBlock]:
    """Extract text blocks from regions of the page that are not occupied by tables."""
    page_width = float(page.width)
    page_height = float(page.height)
    page_bbox = BBox(x0=0, top=0, x1=page_width, bottom=page_height)

    strips = _subtract_regions(page_bbox, table_bboxes, page_width)

    blocks: list[TextBlock] = []
    for strip in strips:
        cropped = page.crop((strip.x0, strip.top, strip.x1, strip.bottom))
        try:
            text = cropped.extract_text(layout=True)
        except Exception:
            text = cropped.extract_text()

        if not text or not text.strip():
            continue

        blocks.append(
            TextBlock(
                text=text.strip(),
                bbox=strip,
                page_num=page_num,
            )
        )

    return blocks
