"""Detect and filter decorative page borders that interfere with table extraction.

Handles three scenarios:
A. Full-page decorative borders mistaken as tables
B. Document borders overlapping with actual table borders
C. Pre-extraction border exclusion via camelot table_areas

Uses pypdfium2 for PDF line/rect geometry inspection.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pypdfium2 as pdfium

from ..models import BBox, BorderLine, RawTableData

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Border detection
# ---------------------------------------------------------------------------

def detect_page_borders(
    pdf_path: str | Path,
    page_num: int,
    margin: float = 10.0,
    area_ratio: float = 0.80,
) -> list[BorderLine]:
    """Identify lines that are decorative page borders using pypdfium2.

    Finds lines/rects spanning >area_ratio of the page width or height
    that sit within `margin` points of the page edges.

    Args:
        pdf_path: Path to the PDF file.
        page_num: Zero-based page index.
        margin: Distance from page edge to consider as border zone.
        area_ratio: Minimum fraction of page dimension a line must span.

    Returns:
        List of BorderLine objects representing detected page borders.
    """
    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        page = pdf[page_num]
        pw = page.get_width()
        ph = page.get_height()
        borders: list[BorderLine] = []

        # Walk all page objects looking for path objects (lines, rects)
        for obj in page.get_objects():
            obj_type = obj.type
            # pdfium object types: UNKNOWN=0, TEXT=1, PATH=2, IMAGE=3, SHADING=4, FORM=5
            if obj_type != 2:  # PATH
                continue

            # Get the bounding box of the path object (in PDF coords, bottom-left origin)
            try:
                left, bottom, right, top = obj.get_pos()
            except Exception:
                continue

            # Convert to top-left origin for our coordinate system
            y0_tl = ph - top
            y1_tl = ph - bottom
            x0 = left
            x1 = right

            dx = abs(x1 - x0)
            dy = abs(y1_tl - y0_tl)

            # Horizontal line/rect spanning most of page width, thin
            if dx > pw * area_ratio and dy < 5:
                y_avg = (y0_tl + y1_tl) / 2
                if y_avg < margin or y_avg > ph - margin:
                    borders.append(BorderLine(x0, y0_tl, x1, y1_tl, "horizontal"))
                    continue

            # Vertical line/rect spanning most of page height, thin
            if dy > ph * area_ratio and dx < 5:
                x_avg = (x0 + x1) / 2
                if x_avg < margin or x_avg > pw - margin:
                    borders.append(BorderLine(x0, y0_tl, x1, y1_tl, "vertical"))

        return borders
    finally:
        pdf.close()


# ---------------------------------------------------------------------------
# Pre-extraction: safe table area computation
# ---------------------------------------------------------------------------

def compute_safe_table_area(
    page_width: float,
    page_height: float,
    border_lines: list[BorderLine],
    inset: float = 5.0,
) -> str | None:
    """Compute a camelot-compatible table_areas string that avoids page borders.

    If borders are detected, returns a string like "x0,y0,x1,y1" (in PDF
    bottom-left-origin coords) that restricts extraction to the interior.
    Returns None if no borders were detected (no restriction needed).

    Note: camelot table_areas uses bottom-left origin (PDF native).
    The border_lines are in top-left origin. We convert here.
    """
    if not border_lines:
        return None

    # Find the innermost border positions (in top-left coords)
    left = 0.0
    right = page_width
    top_tl = 0.0
    bottom_tl = page_height

    for bl in border_lines:
        if bl.orientation == "horizontal":
            y_avg = (bl.y0 + bl.y1) / 2
            if y_avg < page_height / 2:
                top_tl = max(top_tl, y_avg + inset)
            else:
                bottom_tl = min(bottom_tl, y_avg - inset)
        elif bl.orientation == "vertical":
            x_avg = (bl.x0 + bl.x1) / 2
            if x_avg < page_width / 2:
                left = max(left, x_avg + inset)
            else:
                right = min(right, x_avg - inset)

    # Convert to camelot's bottom-left-origin coordinate system
    y0_bl = page_height - top_tl    # top edge (higher y in BL coords)
    y1_bl = page_height - bottom_tl  # bottom edge (lower y in BL coords)

    area = f"{left:.1f},{y0_bl:.1f},{right:.1f},{y1_bl:.1f}"
    logger.debug("Safe table area for page: %s", area)
    return area


# ---------------------------------------------------------------------------
# Post-extraction: full-page border table detection
# ---------------------------------------------------------------------------

def is_border_table(
    bbox: BBox,
    page_width: float,
    page_height: float,
    margin: float = 10.0,
) -> bool:
    """Check if a detected table is actually a page border.

    Returns True if the table bbox closely matches the full page dimensions
    (covers >90% of both width and height).
    """
    width_ratio = bbox.width / page_width if page_width > 0 else 0
    height_ratio = bbox.height / page_height if page_height > 0 else 0
    is_border = width_ratio > 0.90 and height_ratio > 0.90

    if is_border:
        logger.info(
            "Filtered border table (%.0f%% x %.0f%% of page)",
            width_ratio * 100, height_ratio * 100,
        )
    return is_border


# ---------------------------------------------------------------------------
# Post-extraction: trim border overlap artifacts
# ---------------------------------------------------------------------------

def trim_border_overlap(
    table: RawTableData,
    border_lines: list[BorderLine],
    page_height: float,
    tolerance: float = 3.0,
) -> RawTableData:
    """Trim rows/columns that are artifacts from border overlap.

    When a document border overlaps with a table edge, camelot may read the
    border as an extra row or column of empty cells. This function detects
    and removes such artifacts.
    """
    if not border_lines or not table.grid:
        return table

    grid = table.grid
    bbox = table.bbox
    trimmed_top = False
    trimmed_bottom = False
    trimmed_left = False
    trimmed_right = False

    for bl in border_lines:
        if bl.orientation == "horizontal":
            y = (bl.y0 + bl.y1) / 2
            if abs(y - bbox.top) < tolerance and _row_is_empty(grid[0]):
                grid = grid[1:]
                trimmed_top = True
            if grid and abs(y - bbox.bottom) < tolerance and _row_is_empty(grid[-1]):
                grid = grid[:-1]
                trimmed_bottom = True

        elif bl.orientation == "vertical":
            x = (bl.x0 + bl.x1) / 2
            if abs(x - bbox.x0) < tolerance and _col_is_empty(grid, 0):
                grid = [row[1:] for row in grid]
                trimmed_left = True
            if grid and grid[0] and abs(x - bbox.x1) < tolerance and _col_is_empty(grid, -1):
                grid = [row[:-1] for row in grid]
                trimmed_right = True

    if any([trimmed_top, trimmed_bottom, trimmed_left, trimmed_right]):
        logger.info(
            "Trimmed border artifacts: top=%s bottom=%s left=%s right=%s",
            trimmed_top, trimmed_bottom, trimmed_left, trimmed_right,
        )
        col_positions = table.col_positions
        row_positions = table.row_positions
        if trimmed_left and len(col_positions) > 1:
            col_positions = col_positions[1:]
        if trimmed_right and len(col_positions) > 1:
            col_positions = col_positions[:-1]
        if trimmed_top and len(row_positions) > 1:
            row_positions = row_positions[1:]
        if trimmed_bottom and len(row_positions) > 1:
            row_positions = row_positions[:-1]

        return RawTableData(
            grid=grid,
            bbox=table.bbox,
            page_num=table.page_num,
            col_positions=col_positions,
            row_positions=row_positions,
            extraction_method=table.extraction_method,
            accuracy=table.accuracy,
            has_overspill=table.has_overspill,
        )

    return table


def _row_is_empty(row: list[str | None]) -> bool:
    return all(c is None or (isinstance(c, str) and not c.strip()) for c in row)


def _col_is_empty(grid: list[list[str | None]], col_idx: int) -> bool:
    for row in grid:
        if not row:
            continue
        cell = row[col_idx]
        if cell is not None and isinstance(cell, str) and cell.strip():
            return False
    return True
