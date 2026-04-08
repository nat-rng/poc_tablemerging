"""Tests for the TOON encoder."""

from toon_extract.formatting.toon_encoder import encode_table, encode_table_fallback
from toon_extract.models import BBox, Cell, CellSpan, TableGrid


def _make_table(headers: list[str], rows: list[list[str]], mid_section_rows: set[int] | None = None) -> TableGrid:
    mid_section_rows = mid_section_rows or set()
    header_cells = [
        [Cell(text=h, row=0, col=i, is_header=True) for i, h in enumerate(headers)]
    ]
    data_cells = []
    for r, row in enumerate(rows):
        cells = []
        for c, val in enumerate(row):
            cell = Cell(text=val, row=r, col=c)
            if r in mid_section_rows:
                cell.is_mid_section_header = True
                cell.colspan = len(headers)
            cells.append(cell)
        data_cells.append(cells)
    return TableGrid(
        cells=data_cells,
        headers=header_cells,
        col_count=len(headers),
        source_pages=[0],
        bbox_per_page={0: BBox(0, 0, 100, 100)},
    )


class TestToonEncoder:
    def test_simple_table(self):
        table = _make_table(
            ["Description", "Qty", "Price"],
            [["Widget", "10", "5.00"], ["Gadget", "3", "12.50"]],
        )
        result = encode_table(table, "items")
        assert result.startswith("items[2]{Description,Qty,Price}:")
        assert "  Widget,10,5.00" in result
        assert "  Gadget,3,12.50" in result

    def test_pipe_delimiter_when_commas_in_values(self):
        table = _make_table(
            ["Name", "Location"],
            [["John", "Springfield, IL"], ["Jane", "Portland, OR"]],
        )
        result = encode_table(table, "addresses")
        assert "|" in result
        assert "addresses[2|]{Name|Location}:" in result
        assert "  John|Springfield, IL" in result

    def test_mid_section_headers(self):
        table = _make_table(
            ["SKU", "Name", "Price"],
            [
                ["Electronics", "", ""],
                ["E001", "Laptop", "999"],
                ["Furniture", "", ""],
                ["F001", "Desk", "450"],
            ],
            mid_section_rows={0, 2},
        )
        result = encode_table(table, "products")
        assert "#Electronics" in result
        assert "#Furniture" in result
        # Data row count excludes mid-section headers
        assert "products[2]" in result

    def test_empty_cells(self):
        table = _make_table(
            ["A", "B"],
            [["x", ""], ["", "y"]],
        )
        result = encode_table(table, "data")
        assert "  x," in result
        assert "  ,y" in result

    def test_quoting_when_value_contains_delimiter(self):
        table = _make_table(
            ["Note"],
            [['She said "hello"']],
        )
        result = encode_table(table, "notes")
        # Double-quote escaping
        assert '""hello""' in result

    def test_fallback_encoding(self):
        table = _make_table(
            ["A", "B"],
            [["x", "y"]],
        )
        result = encode_table_fallback(table, "data")
        assert "data[1]:" in result
        assert "{A:x,B:y}" in result
