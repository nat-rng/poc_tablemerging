"""Table detection using camelot-py (lattice + stream flavors)."""

from __future__ import annotations

import logging
from pathlib import Path

import camelot

from ..config import ExtractionConfig
from ..models import BBox, RawTableData
from .border_filter import (
    compute_safe_table_area,
    detect_page_borders,
    is_border_table,
    trim_border_overlap,
)

logger = logging.getLogger(__name__)


def _camelot_bbox_to_bbox(
    camelot_bbox: tuple[float, float, float, float],
    page_height: float,
) -> BBox:
    """Convert camelot's bottom-left-origin bbox to top-left-origin BBox.

    Camelot bbox: (x0, y0_bottom, x1, y1_top) where y increases upward.
    Our BBox: (x0, top, x1, bottom) where y increases downward.
    """
    x0, y_bottom, x1, y_top = camelot_bbox
    return BBox(
        x0=x0,
        top=page_height - y_top,
        x1=x1,
        bottom=page_height - y_bottom,
    )


def _camelot_table_to_raw(
    table,
    page_num: int,
    page_height: float,
    method: str,
) -> RawTableData | None:
    """Convert a camelot Table object to internal RawTableData.

    Returns None if the table has no usable data.
    """
    df = table.df
    if df.empty:
        return None

    # Convert DataFrame to grid, replacing empty strings with None
    grid: list[list[str | None]] = []
    for _, row in df.iterrows():
        grid_row: list[str | None] = []
        for val in row:
            s = str(val).strip() if val is not None else ""
            grid_row.append(s if s else None)
        grid.append(grid_row)

    if not grid or not grid[0]:
        return None

    bbox = _camelot_bbox_to_bbox(table._bbox, page_height)

    # Extract column and row positions from camelot
    col_positions = sorted(float(c) for c in table.cols) if hasattr(table, "cols") else []
    row_positions = sorted(float(r) for r in table.rows) if hasattr(table, "rows") else []

    return RawTableData(
        grid=grid,
        bbox=bbox,
        page_num=page_num,
        col_positions=col_positions,
        row_positions=row_positions,
        extraction_method=method,
        accuracy=float(table.accuracy) if hasattr(table, "accuracy") else 0.0,
    )


def detect_tables(
    pdf_path: str | Path,
    page_num: int,
    page_width: float,
    page_height: float,
    config: ExtractionConfig,
) -> list[RawTableData]:
    """Detect tables on a single page using camelot.

    Strategy:
        1. Detect page borders and compute safe extraction area
        2. Try lattice mode (bordered tables)
        3. Try stream mode (borderless tables) as fallback
        4. Filter border tables and trim overlap artifacts
        5. Deduplicate overlapping results

    Args:
        pdf_path: Path to the PDF file.
        page_num: Zero-based page index.
        page_width: Page width in PDF points.
        page_height: Page height in PDF points.
        config: Extraction configuration.

    Returns:
        List of RawTableData, one per detected table.
    """
    pdf_str = str(pdf_path)
    page_str = str(page_num + 1)  # camelot uses 1-based page numbers

    # Step 1: Detect page borders
    border_lines = detect_page_borders(
        pdf_path, page_num,
        margin=config.border_line_margin,
        area_ratio=config.border_area_ratio_threshold,
    )
    safe_area = compute_safe_table_area(
        page_width, page_height, border_lines, inset=config.border_inset,
    )

    results: list[RawTableData] = []

    # Step 2: Try lattice mode (bordered tables)
    lattice_kwargs = {**config.camelot_lattice_kwargs}
    if safe_area:
        lattice_kwargs["table_areas"] = [safe_area]

    try:
        lattice_tables = camelot.read_pdf(
            pdf_str, pages=page_str, flavor="lattice", **lattice_kwargs,
        )
        for t in lattice_tables:
            if float(t.accuracy) < config.camelot_accuracy_threshold:
                logger.debug(
                    "Page %d: skipping lattice table (accuracy %.1f < %.1f)",
                    page_num, t.accuracy, config.camelot_accuracy_threshold,
                )
                continue
            raw = _camelot_table_to_raw(t, page_num, page_height, "lattice")
            if raw is None:
                continue
            if is_border_table(raw.bbox, page_width, page_height, config.border_line_margin):
                continue
            raw = trim_border_overlap(raw, border_lines, page_height)
            if raw.grid:  # still has data after trimming
                results.append(raw)
    except Exception:
        logger.debug("Lattice extraction failed on page %d", page_num, exc_info=True)

    # Step 3: Try stream mode if no lattice results (or prefer_lattice is False)
    if not results or not config.prefer_lattice:
        stream_kwargs = {**config.camelot_stream_kwargs}
        if safe_area:
            stream_kwargs["table_areas"] = [safe_area]

        try:
            stream_tables = camelot.read_pdf(
                pdf_str, pages=page_str, flavor="stream", **stream_kwargs,
            )
            for t in stream_tables:
                if float(t.accuracy) < config.camelot_accuracy_threshold:
                    continue
                raw = _camelot_table_to_raw(t, page_num, page_height, "stream")
                if raw is None:
                    continue
                if is_border_table(raw.bbox, page_width, page_height, config.border_line_margin):
                    continue
                # Skip if overlapping with an existing lattice result
                if any(raw.bbox.overlaps(r.bbox) for r in results):
                    continue
                raw = trim_border_overlap(raw, border_lines, page_height)
                if raw.grid:
                    results.append(raw)
        except Exception:
            logger.debug("Stream extraction failed on page %d", page_num, exc_info=True)

    if results:
        logger.info(
            "Page %d: found %d table(s) [%s]",
            page_num,
            len(results),
            ", ".join(r.extraction_method for r in results),
        )
    else:
        logger.debug("Page %d: no tables detected", page_num)

    return results
