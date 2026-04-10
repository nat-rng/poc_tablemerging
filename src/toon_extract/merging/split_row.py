"""Detect and repair rows that are split across page boundaries."""

from __future__ import annotations

import logging

from ..models import RawTableData

logger = logging.getLogger(__name__)

TableGroup = list[RawTableData]


def _row_fill_count(row: list[str | None]) -> int:
    """Count how many cells in a row have content."""
    return sum(1 for c in row if c is not None and c.strip())


def _is_split_pair(
    last_row: list[str | None],
    first_row: list[str | None],
    expected_cols: int,
) -> bool:
    """Determine if last_row + first_row form a split row.

    A split is likely when:
    - Neither row is fully populated, but together they cover most columns.
    - OR both rows have content in the same column (text was split mid-cell).
    """
    if not last_row or not first_row:
        return False

    fill_last = _row_fill_count(last_row)
    fill_first = _row_fill_count(first_row)

    # Both rows are already fully populated — not a split
    if fill_last >= expected_cols and fill_first >= expected_cols:
        return False

    # Check for complementary pattern: cells filled in one row are empty in the other
    complementary = 0
    overlap = 0
    for a, b in zip(last_row, first_row):
        a_has = a is not None and a.strip() != ""
        b_has = b is not None and b.strip() != ""
        if a_has and not b_has:
            complementary += 1
        elif b_has and not a_has:
            complementary += 1
        elif a_has and b_has:
            overlap += 1

    # Strong split signal: mostly complementary, covers most columns
    total_coverage = complementary + overlap
    if total_coverage >= expected_cols * 0.7 and complementary >= expected_cols * 0.3:
        return True

    # Weaker signal: first row of next page has very few cells and last row is incomplete
    if fill_last < expected_cols * 0.6 and fill_first < expected_cols * 0.5:
        return True

    return False


def _merge_rows(
    last_row: list[str | None],
    first_row: list[str | None],
) -> list[str | None]:
    """Merge two rows that form a split pair."""
    merged: list[str | None] = []
    for a, b in zip(last_row, first_row):
        a_val = (a or "").strip()
        b_val = (b or "").strip()
        if a_val and b_val:
            merged.append(f"{a_val} {b_val}")
        elif a_val:
            merged.append(a_val)
        elif b_val:
            merged.append(b_val)
        else:
            merged.append(None)
    return merged


def repair_split_rows(group: TableGroup) -> TableGroup:
    """Check consecutive fragments for split rows and merge them.

    A split row occurs when the last row of fragment N and the first row
    of fragment N+1 together form a single logical row.
    """
    if len(group) <= 1:
        return group

    repaired: list[RawTableData] = [group[0]]

    for i in range(1, len(group)):
        prev = repaired[-1]
        curr = group[i]

        if not prev.grid or not curr.grid:
            repaired.append(curr)
            continue

        expected_cols = len(prev.grid[0])
        last_row = prev.grid[-1]
        first_row = curr.grid[0]

        if _is_split_pair(last_row, first_row, expected_cols):
            logger.info(
                "Split row detected between page %d and page %d",
                prev.page_num, curr.page_num,
            )
            merged_row = _merge_rows(last_row, first_row)

            # Replace last row of prev with merged, remove first row of curr
            new_prev_grid = prev.grid[:-1] + [merged_row]
            new_curr_grid = curr.grid[1:]

            repaired[-1] = RawTableData(
                grid=new_prev_grid,
                bbox=prev.bbox,
                page_num=prev.page_num,
                col_positions=prev.col_positions,
                row_positions=prev.row_positions,
                extraction_method=prev.extraction_method,
                accuracy=prev.accuracy,
            )

            if new_curr_grid:
                repaired.append(
                    RawTableData(
                        grid=new_curr_grid,
                        bbox=curr.bbox,
                        page_num=curr.page_num,
                        col_positions=curr.col_positions,
                        row_positions=curr.row_positions,
                        extraction_method=curr.extraction_method,
                        accuracy=curr.accuracy,
                    )
                )
        else:
            repaired.append(curr)

    return repaired
