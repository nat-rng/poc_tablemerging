"""Reconstruct merged cells (colspan/rowspan) from the None-grid.

Works with both camelot and pdfplumber output — empty strings from camelot
are normalized to None in the table_detector conversion step.
"""

from __future__ import annotations

import logging

from ..models import Cell, CellSpan, TableGrid, BBox

logger = logging.getLogger(__name__)


def _determine_span_type(rowspan: int, colspan: int) -> CellSpan:
    if rowspan > 1 and colspan > 1:
        return CellSpan.BOTH
    if rowspan > 1:
        return CellSpan.ROWSPAN
    if colspan > 1:
        return CellSpan.COLSPAN
    return CellSpan.NORMAL


def resolve_merged_cells(
    grid: list[list[str | None]],
    source_pages: list[int],
    bbox: BBox,
) -> TableGrid:
    """Resolve a raw grid with None values into a TableGrid with proper Cell objects.

    Two-pass algorithm (horizontal-first to avoid ambiguity):
      Pass 1: For each row, detect horizontal spans (colspan) by scanning
              right from each content cell for consecutive Nones.
      Pass 2: For each cell from Pass 1, detect vertical spans (rowspan) by
              checking if subsequent rows have the full span width unclaimed
              in the original grid.
    """
    if not grid or not grid[0]:
        return TableGrid(
            cells=[], headers=[], col_count=0,
            source_pages=source_pages, bbox_per_page={},
        )

    n_rows = len(grid)
    n_cols = max(len(row) for row in grid)

    # Normalize rows to same length
    norm_grid: list[list[str | None]] = []
    for row in grid:
        padded = list(row) + [None] * (n_cols - len(row))
        norm_grid.append(padded)

    # ── Pass 1: Detect horizontal spans (colspan) per row ─────────────────
    # h_span[r][c] = colspan for the cell at (r, c), or 0 if claimed by another cell
    h_span: list[list[int]] = [[0] * n_cols for _ in range(n_rows)]
    h_claimed: list[list[bool]] = [[False] * n_cols for _ in range(n_rows)]

    for r in range(n_rows):
        c = 0
        while c < n_cols:
            val = norm_grid[r][c]
            if val is not None:
                # Scan right for consecutive Nones
                colspan = 1
                while c + colspan < n_cols and norm_grid[r][c + colspan] is None:
                    colspan += 1
                h_span[r][c] = colspan
                for dc in range(colspan):
                    h_claimed[r][c + dc] = True
                c += colspan
            else:
                c += 1

    # ── Pass 2: Detect vertical spans (rowspan) ──────────────────────────
    # For each cell with h_span > 0, check rows below.
    # A row below contributes to rowspan only if the entire span width
    # consists of unclaimed Nones (i.e., those Nones were NOT horizontally
    # claimed by any content cell in that row).
    v_span: list[list[int]] = [[1] * n_cols for _ in range(n_rows)]
    v_claimed: list[list[bool]] = [[False] * n_cols for _ in range(n_rows)]

    for r in range(n_rows):
        for c in range(n_cols):
            if h_span[r][c] == 0:
                continue
            if v_claimed[r][c]:
                continue

            colspan = h_span[r][c]
            rowspan = 1

            while r + rowspan < n_rows:
                # Check if the entire span width in the next row is:
                # - All None in the original grid
                # - None of them are horizontally claimed by another content cell
                can_extend = True
                for dc in range(colspan):
                    nr, nc = r + rowspan, c + dc
                    if norm_grid[nr][nc] is not None:
                        can_extend = False
                        break
                    # Check if this None was claimed by a horizontal span in its row
                    # (meaning it belongs to a different cell's colspan)
                    if h_span[nr][nc] > 0:
                        # This cell has its own content — can't be part of our rowspan
                        can_extend = False
                        break
                    # Check if this None is part of a horizontal span starting earlier
                    # in the same row (h_claimed but not h_span owner)
                    if h_claimed[nr][nc] and h_span[nr][nc] == 0:
                        # It's claimed by a horizontal span from another cell in this row
                        can_extend = False
                        break
                if can_extend:
                    rowspan += 1
                else:
                    break

            v_span[r][c] = rowspan
            # Mark vertical claim
            for dr in range(rowspan):
                for dc in range(colspan):
                    v_claimed[r + dr][c + dc] = True

    # ── Build Cell grid ───────────────────────────────────────────────────
    result: list[list[Cell | None]] = [[None] * n_cols for _ in range(n_rows)]

    for r in range(n_rows):
        for c in range(n_cols):
            if h_span[r][c] == 0:
                continue

            val = norm_grid[r][c]
            text = val.strip() if val else ""
            colspan = h_span[r][c]
            rowspan = v_span[r][c]
            span_type = _determine_span_type(rowspan, colspan)

            cell = Cell(
                text=text, row=r, col=c,
                rowspan=rowspan, colspan=colspan,
                span_type=span_type,
            )
            result[r][c] = cell

            # Fill placeholders with parent text (for TOON flattening)
            for dr in range(rowspan):
                for dc in range(colspan):
                    if dr == 0 and dc == 0:
                        continue
                    result[r + dr][c + dc] = Cell(
                        text=text, row=r + dr, col=c + dc,
                    )

    # Fill remaining None slots (unclaimed Nones = empty cells)
    for r in range(n_rows):
        for c in range(n_cols):
            if result[r][c] is None:
                result[r][c] = Cell(text="", row=r, col=c)

    cell_grid: list[list[Cell]] = [
        [result[r][c] for c in range(n_cols)]  # type: ignore[misc]
        for r in range(n_rows)
    ]

    # ── Detect mid-section headers ────────────────────────────────────────
    for r in range(n_rows):
        # A row with a single cell spanning all columns
        for c in range(n_cols):
            cell = cell_grid[r][c]
            if cell.colspan == n_cols and cell.text:
                cell.is_mid_section_header = True
                break
        else:
            # Fallback: only col 0 has text in original grid, rest None
            if norm_grid[r][0] is not None and n_cols > 1:
                if all(norm_grid[r][cc] is None for cc in range(1, n_cols)):
                    col0 = cell_grid[r][0]
                    if col0.colspan == 1 and col0.rowspan == 1:
                        col0.is_mid_section_header = True

    # ── Split into headers and data rows ──────────────────────────────────
    # Only the first row is treated as the header.  Sub-header detection is
    # left to the LLM validation pass to avoid false positives on data rows
    # that happen to contain non-numeric text.
    header_rows: list[list[Cell]] = []
    data_rows: list[list[Cell]] = []

    if cell_grid:
        header_rows.append(cell_grid[0])
        for cell in cell_grid[0]:
            cell.is_header = True
        data_rows = cell_grid[1:]

    bbox_per_page = {p: bbox for p in source_pages}

    return TableGrid(
        cells=data_rows,
        headers=header_rows,
        col_count=n_cols,
        source_pages=source_pages,
        bbox_per_page=bbox_per_page,
    )


def _looks_numeric(text: str) -> bool:
    """Quick check if text looks like a number (for header detection)."""
    if not text:
        return False
    cleaned = text.replace(",", "").replace(".", "").replace("-", "").replace("$", "").replace("%", "").strip()
    return cleaned.isdigit()
