"""Tests for cross-page table detection and merging."""

from toon_extract.config import ExtractionConfig
from toon_extract.merging.cross_page import detect_table_groups, merge_grids
from toon_extract.models import BBox, PageContent, RawTableData, TextBlock


def _make_page(
    page_num: int,
    tables: list[RawTableData],
    page_height: float = 800.0,
) -> PageContent:
    return PageContent(
        page_num=page_num,
        page_width=600.0,
        page_height=page_height,
        blocks=list(tables),
    )


def _make_table(
    grid: list[list[str | None]],
    page_num: int,
    top: float,
    bottom: float,
    col_positions: list[float] | None = None,
) -> RawTableData:
    col_positions = col_positions or [10.0, 100.0, 200.0, 300.0]
    return RawTableData(
        grid=grid,
        bbox=BBox(x0=10, top=top, x1=300, bottom=bottom),
        page_num=page_num,
        col_positions=col_positions,
        row_positions=[top, top + 20, bottom],
        extraction_method="lattice",
    )


class TestDetectTableGroups:
    def test_single_page_table(self):
        t = _make_table([["A", "B"], ["1", "2"]], 0, top=100, bottom=200)
        pages = [_make_page(0, [t])]
        config = ExtractionConfig()

        groups = detect_table_groups(pages, config)
        assert len(groups) == 1
        assert len(groups[0]) == 1

    def test_cross_page_merge(self):
        config = ExtractionConfig()
        # Table ending near bottom of page 0
        t1 = _make_table([["A", "B"], ["1", "2"]], 0, top=100, bottom=780)
        # Table starting near top of page 1 with same columns
        t2 = _make_table([["A", "B"], ["3", "4"]], 1, top=20, bottom=200)

        pages = [_make_page(0, [t1]), _make_page(1, [t2])]
        groups = detect_table_groups(pages, config)

        assert len(groups) == 1
        assert len(groups[0]) == 2

    def test_no_merge_different_columns(self):
        config = ExtractionConfig()
        t1 = _make_table([["A", "B"], ["1", "2"]], 0, top=100, bottom=780,
                         col_positions=[10, 100, 200, 300])
        t2 = _make_table([["X", "Y", "Z"], ["a", "b", "c"]], 1, top=20, bottom=200,
                         col_positions=[10, 80, 160, 240, 320])

        pages = [_make_page(0, [t1]), _make_page(1, [t2])]
        groups = detect_table_groups(pages, config)

        assert len(groups) == 2

    def test_no_merge_table_not_at_boundary(self):
        config = ExtractionConfig()
        t1 = _make_table([["A", "B"], ["1", "2"]], 0, top=100, bottom=400)  # mid-page
        t2 = _make_table([["A", "B"], ["3", "4"]], 1, top=20, bottom=200)
        # Add text block after t1 so it's not the last content on the page
        text_after = TextBlock(
            text="Some text after the table",
            bbox=BBox(x0=10, top=500, x1=300, bottom=520),
            page_num=0,
        )

        page0 = PageContent(page_num=0, page_width=600, page_height=800, blocks=[t1, text_after])
        page1 = _make_page(1, [t2])
        pages = [page0, page1]
        groups = detect_table_groups(pages, config)

        assert len(groups) == 2


class TestMergeGrids:
    def test_merge_two_fragments(self):
        t1 = _make_table([["H1", "H2"], ["a", "b"]], 0, top=100, bottom=780)
        t2 = _make_table([["c", "d"]], 1, top=20, bottom=200)

        merged = merge_grids([t1, t2])
        assert len(merged.grid) == 3
        assert merged.grid[0] == ["H1", "H2"]
        assert merged.grid[1] == ["a", "b"]
        assert merged.grid[2] == ["c", "d"]

    def test_single_fragment(self):
        t = _make_table([["A", "B"]], 0, top=100, bottom=200)
        result = merge_grids([t])
        assert result is t
