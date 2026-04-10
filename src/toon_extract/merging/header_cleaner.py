"""Detect and remove repeated headers in multi-page table fragments."""

from __future__ import annotations

import difflib
import logging

from ..config import ExtractionConfig
from ..models import RawTableData

logger = logging.getLogger(__name__)

TableGroup = list[RawTableData]


def _row_text(row: list[str | None]) -> str:
    """Normalize a row into a comparable string."""
    return "|".join((c or "").strip().lower() for c in row)


def _rows_similar(row_a: list[str | None], row_b: list[str | None], threshold: float) -> bool:
    """Check if two rows are similar enough to be considered the same header."""
    text_a = _row_text(row_a)
    text_b = _row_text(row_b)
    if not text_a and not text_b:
        return True
    if not text_a or not text_b:
        return False
    return difflib.SequenceMatcher(None, text_a, text_b).ratio() >= threshold


def detect_repeated_header_count(
    header_rows: list[list[str | None]],
    fragment_grid: list[list[str | None]],
    threshold: float,
    max_check: int,
) -> int:
    """Return how many leading rows of fragment_grid are repeated headers.

    Compares the first `max_check` rows of fragment_grid against header_rows.
    """
    if not header_rows or not fragment_grid:
        return 0

    count = 0
    for i, header_row in enumerate(header_rows[:max_check]):
        if i >= len(fragment_grid):
            break
        if _rows_similar(header_row, fragment_grid[i], threshold):
            count += 1
        else:
            break  # headers must be contiguous from the top
    return count


def clean_repeated_headers(
    group: TableGroup,
    config: ExtractionConfig,
) -> TableGroup:
    """Remove repeated header rows from continuation fragments in a table group.

    The first fragment's leading rows are treated as the canonical header.
    Subsequent fragments have their leading rows checked for repetition.
    Returns a new list with cleaned grids (original objects are not mutated).
    """
    if len(group) <= 1:
        return group

    first = group[0]
    # Use the first few rows of the first fragment as the header reference
    header_ref = first.grid[: config.max_header_rows_to_check]

    cleaned: list[RawTableData] = [first]

    for frag in group[1:]:
        n_repeated = detect_repeated_header_count(
            header_ref,
            frag.grid,
            config.header_similarity_threshold,
            config.max_header_rows_to_check,
        )
        if n_repeated > 0:
            logger.info(
                "Page %d: removing %d repeated header row(s)",
                frag.page_num, n_repeated,
            )
            new_grid = frag.grid[n_repeated:]
            cleaned.append(
                RawTableData(
                    grid=new_grid,
                    bbox=frag.bbox,
                    page_num=frag.page_num,
                    col_positions=frag.col_positions,
                    row_positions=frag.row_positions,
                    extraction_method=frag.extraction_method,
                    accuracy=frag.accuracy,
                )
            )
        else:
            cleaned.append(frag)

    return cleaned
