"""Tests for cell merger (colspan/rowspan reconstruction)."""

from toon_extract.merging.cell_merger import resolve_merged_cells
from toon_extract.models import BBox, CellSpan


DUMMY_BBOX = BBox(0, 0, 100, 100)


class TestResolveMergedCells:
    def test_simple_grid_no_merges(self):
        grid = [
            ["A", "B", "C"],
            ["1", "2", "3"],
            ["4", "5", "6"],
        ]
        table = resolve_merged_cells(grid, [0], DUMMY_BBOX)
        assert table.col_count == 3
        assert len(table.headers) == 1
        assert len(table.cells) == 2
        assert table.cells[0][0].text == "1"

    def test_colspan_detection(self):
        grid = [
            ["Name", "Score", None],  # Score spans 2 cols
            ["Alice", "95", "A"],
        ]
        table = resolve_merged_cells(grid, [0], DUMMY_BBOX)
        # Header row: "Score" should have colspan=2
        header_cells = table.headers[0]
        score_cell = header_cells[1]
        assert score_cell.text == "Score"
        assert score_cell.colspan == 2

    def test_rowspan_detection(self):
        grid = [
            ["Category", "Item", "Value"],
            ["Revenue", "Sales", "100"],
            [None, "Services", "200"],  # Revenue spans 2 rows
        ]
        table = resolve_merged_cells(grid, [0], DUMMY_BBOX)
        # The data rows: first data row has "Revenue", second should have it filled
        # (because it's a rowspan, the placeholder gets the parent's text)
        assert table.cells[0][0].text == "Revenue"
        assert table.cells[1][0].text == "Revenue"  # filled from rowspan

    def test_mid_section_header_detection(self):
        grid = [
            ["Col1", "Col2", "Col3"],
            ["Section A", None, None],  # mid-section header
            ["x", "y", "z"],
        ]
        table = resolve_merged_cells(grid, [0], DUMMY_BBOX)
        # Row 0 of data (after header) should be mid-section header
        assert table.cells[0][0].is_mid_section_header

    def test_empty_grid(self):
        table = resolve_merged_cells([], [0], DUMMY_BBOX)
        assert table.col_count == 0
        assert table.cells == []
        assert table.headers == []

    def test_combined_colspan_rowspan(self):
        grid = [
            ["H1", "H2", "H3"],
            ["Merged", None, "X"],
            [None, None, "Y"],  # Merged spans 2x2 (rows 1-2, cols 0-1)
        ]
        table = resolve_merged_cells(grid, [0], DUMMY_BBOX)
        data = table.cells
        assert data[0][0].text == "Merged"
        assert data[0][0].colspan == 2
        assert data[0][0].rowspan == 2
        assert data[0][0].span_type == CellSpan.BOTH
