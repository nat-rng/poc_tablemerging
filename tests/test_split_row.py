"""Tests for split row detection and repair."""

from toon_extract.merging.split_row import repair_split_rows
from toon_extract.models import BBox, RawTableData


DUMMY_BBOX = BBox(0, 0, 100, 100)


def _make_frag(grid: list[list[str | None]], page: int = 0) -> RawTableData:
    return RawTableData(
        grid=grid, bbox=DUMMY_BBOX, page_num=page,
        col_positions=[0, 50, 100], row_positions=[0, 10, 20],
        extraction_method="lattice",
    )


class TestRepairSplitRows:
    def test_complementary_split(self):
        # Last row of page 0 has cols 0-1, first row of page 1 has cols 2-3
        frag1 = _make_frag([
            ["H1", "H2", "H3", "H4"],
            ["a", "b", None, None],
        ], page=0)
        frag2 = _make_frag([
            [None, None, "c", "d"],
            ["e", "f", "g", "h"],
        ], page=1)

        result = repair_split_rows([frag1, frag2])
        assert len(result) == 2
        # Last row of frag1 should now be merged
        assert result[0].grid[-1] == ["a", "b", "c", "d"]
        # First row of frag2 should be removed
        assert result[1].grid == [["e", "f", "g", "h"]]

    def test_no_split(self):
        frag1 = _make_frag([
            ["H1", "H2"],
            ["a", "b"],
        ], page=0)
        frag2 = _make_frag([
            ["c", "d"],
        ], page=1)

        result = repair_split_rows([frag1, frag2])
        # No split detected — grids unchanged
        assert result[0].grid == frag1.grid
        assert result[1].grid == frag2.grid

    def test_single_fragment(self):
        frag = _make_frag([["A", "B"]], page=0)
        result = repair_split_rows([frag])
        assert result == [frag]

    def test_text_merge_when_both_cells_have_content(self):
        frag1 = _make_frag([
            ["H1", "H2", "H3"],
            ["hello", None, None],
        ], page=0)
        frag2 = _make_frag([
            ["world", "x", "y"],
            ["a", "b", "c"],
        ], page=1)

        result = repair_split_rows([frag1, frag2])
        # The merged row should concatenate overlapping cells
        merged_row = result[0].grid[-1]
        assert merged_row[0] == "hello world"
        assert merged_row[1] == "x"
        assert merged_row[2] == "y"
