"""End-to-end pipeline tests using generated fixture PDFs."""

import pytest

from toon_extract import ExtractionConfig, extract_document


class TestSimpleTable:
    def test_extracts_table_and_text(self, simple_table_pdf):
        config = ExtractionConfig(llm_enabled=False)
        result = extract_document(simple_table_pdf, config)

        # Should contain the table in TOON format
        assert "[" in result  # array count marker
        assert "{" in result  # field names
        assert ":" in result  # TOON separator

        # Should contain surrounding text
        assert "Invoice" in result or "invoice" in result.lower()

    def test_table_has_correct_row_count(self, simple_table_pdf):
        config = ExtractionConfig(llm_enabled=False)
        result = extract_document(simple_table_pdf, config)

        # 3 data rows (Widget A, Widget B, Shipping)
        # Find the TOON header line with the count
        for line in result.split("\n"):
            if "[" in line and "{" in line and "]" in line:
                # Extract the count from e.g. "table[3]{...}:"
                count_str = line.split("[")[1].split("]")[0]
                # Remove delimiter marker if present
                count_str = count_str.replace("|", "")
                assert int(count_str) == 3
                break


class TestMultipageTable:
    def test_merges_across_pages(self, multipage_table_pdf):
        config = ExtractionConfig(llm_enabled=False)
        result = extract_document(multipage_table_pdf, config)

        # Should have a single table with many rows (50 products)
        # Count data lines (lines starting with 2 spaces that aren't comments)
        lines = result.split("\n")
        data_lines = [l for l in lines if l.startswith("  ") and not l.strip().startswith("#")]

        # Should have close to 50 data rows after header dedup
        assert len(data_lines) >= 45

    def test_contains_surrounding_text(self, multipage_table_pdf):
        config = ExtractionConfig(llm_enabled=False)
        result = extract_document(multipage_table_pdf, config)
        assert "Product Catalog" in result or "catalog" in result.lower()


class TestMergedCells:
    def test_handles_merged_cells(self, merged_cells_pdf):
        config = ExtractionConfig(llm_enabled=False)
        result = extract_document(merged_cells_pdf, config)

        # Should contain the table data
        assert "Revenue" in result or "revenue" in result.lower()
        # Should produce valid TOON
        assert "[" in result
        assert "{" in result


class TestMixedContent:
    def test_multiple_tables_with_text(self, mixed_content_pdf):
        config = ExtractionConfig(llm_enabled=False)
        result = extract_document(mixed_content_pdf, config)

        # Should have two tables
        toon_headers = [l for l in result.split("\n") if "[" in l and "{" in l and ":" in l]
        assert len(toon_headers) >= 2

        # Should have interleaved text
        assert "Annual Report" in result or "annual" in result.lower()
        assert "Operating expenses" in result or "operating" in result.lower()
