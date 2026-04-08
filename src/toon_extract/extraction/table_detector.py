"""Table detection with strategy cascade: lines -> text -> mixed."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from ..models import BBox, RawTableData

if TYPE_CHECKING:
    import pdfplumber.page

logger = logging.getLogger(__name__)

# Strategy definitions: tried in order until one yields results.
STRATEGIES: list[dict] = [
    # 1. Bordered tables (most reliable)
    {
        "vertical_strategy": "lines",
        "horizontal_strategy": "lines",
    },
    # 2. Borderless tables (text alignment)
    {
        "vertical_strategy": "text",
        "horizontal_strategy": "text",
        "snap_tolerance": 5,
        "join_tolerance": 5,
        "min_words_vertical": 3,
        "min_words_horizontal": 1,
    },
    # 3. Mixed: vertical lines + horizontal text (partial borders)
    {
        "vertical_strategy": "lines",
        "horizontal_strategy": "text",
        "snap_tolerance": 5,
        "join_tolerance": 5,
    },
]


def _extract_col_row_positions(table_obj) -> tuple[list[float], list[float]]:
    """Pull column and row boundary positions from a pdfplumber Table."""
    # table_obj.cells is a list of (x0, top, x1, bottom) tuples.
    xs: set[float] = set()
    ys: set[float] = set()
    for cell in table_obj.cells:
        x0, top, x1, bottom = cell
        xs.update((x0, x1))
        ys.update((top, bottom))
    return sorted(xs), sorted(ys)


def _table_bbox(table_obj) -> BBox:
    return BBox(
        x0=table_obj.bbox[0],
        top=table_obj.bbox[1],
        x1=table_obj.bbox[2],
        bottom=table_obj.bbox[3],
    )


def detect_tables(
    page: pdfplumber.page.Page,
    page_num: int,
    *,
    snap_tolerance: float = 4.0,
    join_tolerance: float = 4.0,
) -> list[RawTableData]:
    """Detect tables on a single page using a strategy cascade.

    Returns a list of RawTableData, one per detected table.
    """
    for idx, base_settings in enumerate(STRATEGIES):
        settings = {**base_settings}
        # Apply caller overrides for tolerance on the first strategy
        if idx == 0:
            settings.setdefault("snap_tolerance", snap_tolerance)
            settings.setdefault("join_tolerance", join_tolerance)

        try:
            tables = page.find_tables(table_settings=settings)
        except Exception:
            logger.debug("Strategy %d failed on page %d", idx, page_num, exc_info=True)
            continue

        if not tables:
            continue

        strategy_name = settings.get("vertical_strategy", "?")
        if settings.get("horizontal_strategy") != strategy_name:
            strategy_name = "mixed"

        results: list[RawTableData] = []
        for tbl in tables:
            grid = tbl.extract()
            if not grid or not grid[0]:
                continue
            col_pos, row_pos = _extract_col_row_positions(tbl)
            results.append(
                RawTableData(
                    grid=grid,
                    bbox=_table_bbox(tbl),
                    page_num=page_num,
                    col_positions=col_pos,
                    row_positions=row_pos,
                    strategy_used=strategy_name,
                )
            )

        if results:
            logger.info(
                "Page %d: found %d table(s) with strategy %d (%s)",
                page_num, len(results), idx, strategy_name,
            )
            return results

    logger.debug("Page %d: no tables detected across all strategies", page_num)
    return []
