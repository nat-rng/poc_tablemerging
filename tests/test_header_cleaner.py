"""Tests for repeated header cleaning."""

from toon_extract.merging.header_cleaner import clean_repeated_headers, detect_repeated_header_count
from toon_extract.config import ExtractionConfig
from toon_extract.models import BBox, RawTableData


DUMMY_BBOX = BBox(0, 0, 100, 100)


def _make_frag(grid: list[list[str | None]], page: int = 0) -> RawTableData:
    return RawTableData(
        grid=grid, bbox=DUMMY_BBOX, page_num=page,
        col_positions=[0, 50, 100], row_positions=[0, 10, 20],
        extraction_method="lattice",
    )


class TestDetectRepeatedHeaderCount:
    def test_exact_match(self):
        header = [["Name", "Age", "City"]]
        frag_grid = [["Name", "Age", "City"], ["Alice", "30", "NYC"]]
        assert detect_repeated_header_count(header, frag_grid, 0.85, 3) == 1

    def test_fuzzy_match(self):
        header = [["Name", "Age", "City"]]
        frag_grid = [["Name", "Age", "City "], ["Alice", "30", "NYC"]]  # trailing space
        assert detect_repeated_header_count(header, frag_grid, 0.85, 3) == 1

    def test_no_match(self):
        header = [["Name", "Age", "City"]]
        frag_grid = [["Alice", "30", "NYC"]]
        assert detect_repeated_header_count(header, frag_grid, 0.85, 3) == 0

    def test_multi_row_header(self):
        header = [["Category", "Details", ""], ["", "Sub1", "Sub2"]]
        frag_grid = [["Category", "Details", ""], ["", "Sub1", "Sub2"], ["x", "y", "z"]]
        assert detect_repeated_header_count(header, frag_grid, 0.85, 3) == 2


class TestCleanRepeatedHeaders:
    def test_removes_repeated_header(self):
        config = ExtractionConfig()
        frag1 = _make_frag([["A", "B"], ["1", "2"], ["3", "4"]], page=0)
        frag2 = _make_frag([["A", "B"], ["5", "6"]], page=1)

        result = clean_repeated_headers([frag1, frag2], config)
        assert len(result) == 2
        assert result[0].grid == frag1.grid
        assert result[1].grid == [["5", "6"]]

    def test_single_fragment_unchanged(self):
        config = ExtractionConfig()
        frag = _make_frag([["A", "B"], ["1", "2"]], page=0)
        result = clean_repeated_headers([frag], config)
        assert result == [frag]

    def test_no_repeated_header(self):
        config = ExtractionConfig()
        frag1 = _make_frag([["A", "B"], ["1", "2"]], page=0)
        frag2 = _make_frag([["3", "4"], ["5", "6"]], page=1)

        result = clean_repeated_headers([frag1, frag2], config)
        assert result[1].grid == frag2.grid
