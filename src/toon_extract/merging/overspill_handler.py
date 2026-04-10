"""Handle overspilling rows -- content bleeding past detected table boundaries.

Detects text blocks that are immediately adjacent to a table boundary and
contain tabular structure (likely a row that wasn't captured by camelot).
"""

from __future__ import annotations

import logging
import re

from ..models import BBox, PageContent, RawTableData, TextBlock

logger = logging.getLogger(__name__)

# Maximum vertical gap (in points) between a table edge and a text block
# for the text to be considered potential overspill.
DEFAULT_OVERSPILL_THRESHOLD = 20.0

# Minimum number of tab/multi-space separators in a line to look tabular
MIN_SEPARATORS = 1


def detect_and_absorb_overspill(
    pages: list[PageContent],
    threshold: float = DEFAULT_OVERSPILL_THRESHOLD,
) -> list[PageContent]:
    """Scan all pages for text blocks that look like overspilling table rows.

    For each page, checks text blocks immediately above or below a table.
    If the text has tabular structure (multiple column-like segments), it is
    absorbed into the nearest table as an additional row.

    Args:
        pages: List of PageContent from per-page extraction.
        threshold: Maximum gap (in pt) between table edge and text block.

    Returns:
        Updated list of PageContent with overspill absorbed.
    """
    updated_pages: list[PageContent] = []

    for pc in pages:
        tables = [b for b in pc.blocks if isinstance(b, RawTableData)]
        texts = [b for b in pc.blocks if isinstance(b, TextBlock)]

        if not tables or not texts:
            updated_pages.append(pc)
            continue

        absorbed_text_ids: set[int] = set()
        updated_tables: dict[int, RawTableData] = {}

        for table in tables:
            table_id = id(table)
            current_table = table

            for text_block in texts:
                if id(text_block) in absorbed_text_ids:
                    continue

                position = _classify_adjacency(current_table.bbox, text_block.bbox, threshold)
                if position is None:
                    continue

                # Check if the text looks like a table row
                parsed_row = _parse_as_table_row(
                    text_block.text,
                    current_table.grid[0] if current_table.grid else [],
                )
                if parsed_row is None:
                    continue

                # Absorb into table
                current_table = _absorb_row(current_table, parsed_row, position)
                absorbed_text_ids.add(id(text_block))
                logger.info(
                    "Page %d: absorbed overspill text %s of table (%.0f, %.0f)",
                    pc.page_num, position,
                    current_table.bbox.top, current_table.bbox.bottom,
                )

            if id(table) != id(current_table):
                updated_tables[table_id] = current_table

        # Rebuild blocks list with updated tables and without absorbed text
        new_blocks = []
        for block in pc.blocks:
            if isinstance(block, TextBlock) and id(block) in absorbed_text_ids:
                continue
            if isinstance(block, RawTableData) and id(block) in updated_tables:
                new_blocks.append(updated_tables[id(block)])
            else:
                new_blocks.append(block)

        updated_pages.append(PageContent(
            page_num=pc.page_num,
            page_width=pc.page_width,
            page_height=pc.page_height,
            blocks=new_blocks,
        ))

    return updated_pages


def _classify_adjacency(
    table_bbox: BBox,
    text_bbox: BBox,
    threshold: float,
) -> str | None:
    """Determine if a text block is adjacent to a table edge.

    Returns "above", "below", or None.
    """
    # Text is just above the table
    if (table_bbox.top - text_bbox.bottom) >= 0 and (table_bbox.top - text_bbox.bottom) <= threshold:
        # Check horizontal overlap
        if text_bbox.x1 > table_bbox.x0 and text_bbox.x0 < table_bbox.x1:
            return "above"

    # Text is just below the table
    if (text_bbox.top - table_bbox.bottom) >= 0 and (text_bbox.top - table_bbox.bottom) <= threshold:
        if text_bbox.x1 > table_bbox.x0 and text_bbox.x0 < table_bbox.x1:
            return "below"

    return None


def _parse_as_table_row(
    text: str,
    reference_row: list[str | None],
) -> list[str | None] | None:
    """Try to parse a text block as a table row.

    Uses tab characters or multiple spaces as column separators.
    Validates against the reference row's column count.

    Returns a list of cell values, or None if the text doesn't look tabular.
    """
    # Try tab-separated first
    if "\t" in text:
        cells = [c.strip() or None for c in text.split("\t")]
    else:
        # Try multi-space separation (3+ spaces)
        cells = [c.strip() or None for c in re.split(r" {3,}", text.strip())]

    if len(cells) < 2:
        return None

    # Check if column count matches (exact or close)
    ref_cols = len(reference_row) if reference_row else 0
    if ref_cols > 0 and abs(len(cells) - ref_cols) > 1:
        return None

    # Pad or trim to match reference column count
    if ref_cols > 0:
        if len(cells) < ref_cols:
            cells.extend([None] * (ref_cols - len(cells)))
        elif len(cells) > ref_cols:
            cells = cells[:ref_cols]

    return cells


def _absorb_row(
    table: RawTableData,
    row: list[str | None],
    position: str,
) -> RawTableData:
    """Add a parsed overspill row to a table.

    Args:
        table: The table to modify.
        row: The parsed row data.
        position: "above" or "below" indicating where to insert.

    Returns:
        New RawTableData with the row absorbed.
    """
    grid = list(table.grid)
    if position == "above":
        grid.insert(0, row)
    else:
        grid.append(row)

    return RawTableData(
        grid=grid,
        bbox=table.bbox,
        page_num=table.page_num,
        col_positions=table.col_positions,
        row_positions=table.row_positions,
        extraction_method=table.extraction_method,
        accuracy=table.accuracy,
        has_overspill=True,
    )
