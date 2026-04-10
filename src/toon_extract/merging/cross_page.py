"""Detect and merge tables that span multiple pages."""

from __future__ import annotations

import logging

from ..config import ExtractionConfig
from ..models import PageContent, RawTableData

logger = logging.getLogger(__name__)

TableGroup = list[RawTableData]  # ordered list of fragments forming one logical table


def _columns_match(
    a: RawTableData,
    b: RawTableData,
    tolerance: float,
) -> bool:
    """Check if two table fragments have compatible column structures."""
    cols_a = len(a.grid[0]) if a.grid else 0
    cols_b = len(b.grid[0]) if b.grid else 0
    if cols_a != cols_b:
        return False

    # Compare column boundary x-positions.  The col_positions list includes
    # both left and right edges of every cell, so deduplicate to unique
    # boundaries.  We compare the interior boundaries (skip first and last
    # which are just the table edges).
    def interior(positions: list[float]) -> list[float]:
        unique = sorted(set(positions))
        if len(unique) <= 2:
            return []
        return unique[1:-1]

    int_a = interior(a.col_positions)
    int_b = interior(b.col_positions)

    if len(int_a) != len(int_b):
        # Different number of interior column boundaries — mismatch.
        return False

    for pa, pb in zip(int_a, int_b):
        if abs(pa - pb) > tolerance:
            return False
    return True


def _is_continuation(
    prev_table: RawTableData,
    next_table: RawTableData,
    prev_page: PageContent,
    next_page: PageContent,
    config: ExtractionConfig,
) -> bool:
    """Determine if next_table is a continuation of prev_table across pages."""
    # Column structures must match
    if not _columns_match(prev_table, next_table, config.cross_page_column_tolerance):
        return False

    # Check position: either near page edges OR the last/first block on the page.
    # This handles PDFs with large margins where tables don't reach the edge.
    near_bottom = prev_table.bbox.near_page_bottom(
        prev_page.page_height, config.page_margin_tolerance
    )
    near_top = next_table.bbox.near_page_top(config.page_top_margin_tolerance)

    # Fallback: check if table is the last/first content block on the page
    is_last_block = True
    is_first_block = True
    for block in prev_page.blocks:
        if isinstance(block, RawTableData):
            continue
        if block.bbox.top > prev_table.bbox.bottom:
            is_last_block = False
            break
    for block in next_page.blocks:
        if isinstance(block, RawTableData):
            continue
        if block.bbox.bottom < next_table.bbox.top:
            is_first_block = False
            break

    if not (near_bottom or is_last_block):
        return False
    if not (near_top or is_first_block):
        return False

    return True


def detect_table_groups(
    pages: list[PageContent],
    config: ExtractionConfig,
) -> list[TableGroup]:
    """Walk consecutive pages and group table fragments that form a single logical table.

    Returns a list of TableGroups.  Single-page tables appear as groups of length 1.
    Tables that are not the last/first on their pages are never merged.
    """
    # Collect all RawTableData in page order, keeping track of which page they're on.
    per_page: dict[int, list[RawTableData]] = {}
    for pc in pages:
        tables = [b for b in pc.blocks if isinstance(b, RawTableData)]
        if tables:
            per_page[pc.page_num] = tables

    if not per_page:
        return []

    # Build groups by checking consecutive pages
    assigned: set[int] = set()  # id() of tables already in a group
    groups: list[TableGroup] = []

    sorted_page_nums = sorted(per_page.keys())

    for i, pn in enumerate(sorted_page_nums):
        page_tables = per_page[pn]
        for tidx, tbl in enumerate(page_tables):
            if id(tbl) in assigned:
                continue

            group: TableGroup = [tbl]
            assigned.add(id(tbl))

            # Only the *last* table on a page can continue to the next page
            if tidx != len(page_tables) - 1:
                groups.append(group)
                continue

            # Walk forward through subsequent pages
            current = tbl
            for j in range(i + 1, len(sorted_page_nums)):
                next_pn = sorted_page_nums[j]
                next_page_tables = per_page[next_pn]

                # Only the *first* table on the next page can be a continuation
                candidate = next_page_tables[0]
                if id(candidate) in assigned:
                    break

                # Find the page objects for current and next tables
                current_page = next(
                    (p for p in pages if p.page_num == current.page_num), None
                )
                next_page = next(
                    (p for p in pages if p.page_num == next_pn), None
                )
                if current_page is None or next_page is None:
                    break

                if _is_continuation(current, candidate, current_page, next_page, config):
                    group.append(candidate)
                    assigned.add(id(candidate))
                    current = candidate
                    # If this candidate is NOT the last table on its page,
                    # the chain stops here.
                    if candidate is not next_page_tables[-1]:
                        break
                else:
                    break

            groups.append(group)

    # Pick up any remaining unassigned tables (shouldn't happen, but be safe)
    for pn in sorted_page_nums:
        for tbl in per_page[pn]:
            if id(tbl) not in assigned:
                groups.append([tbl])
                assigned.add(id(tbl))

    logger.info(
        "Detected %d table group(s): %s",
        len(groups),
        [len(g) for g in groups],
    )
    return groups


def merge_grids(group: TableGroup) -> RawTableData:
    """Merge a group of table fragments into a single RawTableData.

    The first fragment's metadata (bbox, col_positions) is used as the basis.
    Grids are concatenated row-wise.
    """
    if len(group) == 1:
        return group[0]

    merged_grid: list[list[str | None]] = []
    all_pages: list[int] = []

    for frag in group:
        merged_grid.extend(frag.grid)
        all_pages.append(frag.page_num)

    base = group[0]
    return RawTableData(
        grid=merged_grid,
        bbox=base.bbox,
        page_num=base.page_num,
        col_positions=base.col_positions,
        row_positions=base.row_positions,  # from first fragment
        extraction_method=base.extraction_method,
        accuracy=base.accuracy,
    )
