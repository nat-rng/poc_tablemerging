"""Encode TableGrid objects into TOON (Token Optimised Notation) format."""

from __future__ import annotations

from ..models import Cell, TableGrid


def _needs_quoting(value: str, delimiter: str) -> bool:
    """Check if a value must be quoted because it contains the delimiter or newlines."""
    return delimiter in value or "\n" in value or '"' in value


def _quote(value: str) -> str:
    """TOON-quote a value: wrap in double quotes, escape internal quotes."""
    escaped = value.replace('"', '""')
    return f'"{escaped}"'


def _choose_delimiter(table: TableGrid) -> tuple[str, str]:
    """Pick the best delimiter for a table.

    Returns (delimiter_char, toon_delimiter_marker).
    The marker goes inside the count brackets: [N|] for pipe.
    """
    all_values: list[str] = []
    for row in table.headers:
        all_values.extend(c.text for c in row)
    for row in table.cells:
        all_values.extend(c.text for c in row)

    has_commas = any("," in v for v in all_values)
    has_pipes = any("|" in v for v in all_values)

    if not has_commas:
        return (",", "")
    if not has_pipes:
        return ("|", "|")
    # Both present — use comma with quoting
    return (",", "")


def _flatten_headers(table: TableGrid) -> list[str]:
    """Produce a flat list of column header strings.

    For multi-row headers, join vertically stacked header cells with ' / '.
    """
    if not table.headers:
        return [f"col{i}" for i in range(table.col_count)]

    if len(table.headers) == 1:
        return [c.text or f"col{i}" for i, c in enumerate(table.headers[0])]

    # Multi-row headers: merge vertically
    merged: list[str] = []
    for col_idx in range(table.col_count):
        parts: list[str] = []
        for header_row in table.headers:
            if col_idx < len(header_row):
                text = header_row[col_idx].text.strip()
                if text and text not in parts:
                    parts.append(text)
        merged.append(" / ".join(parts) if parts else f"col{col_idx}")
    return merged


def _format_cell(text: str, delimiter: str) -> str:
    """Format a single cell value for TOON output."""
    if not text:
        return ""
    if _needs_quoting(text, delimiter):
        return _quote(text)
    return text


def encode_table(table: TableGrid, name: str = "table") -> str:
    """Encode a TableGrid into TOON notation.

    Format:
        name[rowCount]{field1,field2,...}:
          val1,val2,...
          val3,val4,...

    Mid-section headers appear as:
          #SectionName

    Rowspan cells are flattened by repeating the value in each spanned row.
    """
    delimiter, delim_marker = _choose_delimiter(table)
    headers = _flatten_headers(table)

    # Count data rows (excluding mid-section header rows)
    data_row_count = sum(
        1 for row in table.cells
        if not any(c.is_mid_section_header for c in row)
    )

    # Build the header line
    header_fields = delimiter.join(headers)
    header_line = f"{name}[{data_row_count}{delim_marker}]{{{header_fields}}}:"

    # Build data rows
    lines: list[str] = [header_line]
    for row in table.cells:
        # Check if this row is a mid-section header
        mid_header = next((c for c in row if c.is_mid_section_header), None)
        if mid_header:
            lines.append(f"  #{mid_header.text}")
            continue

        cell_values = [_format_cell(c.text, delimiter) for c in row]
        row_str = delimiter.join(cell_values)
        lines.append(f"  {row_str}")

    return "\n".join(lines)


def encode_table_fallback(table: TableGrid, name: str = "table") -> str:
    """Fallback TOON encoding for non-uniform tables (list-of-objects format).

    Format:
        name[count]:
          {key1:val1,key2:val2}
          {key1:val3}
    """
    headers = _flatten_headers(table)
    rows: list[str] = []

    for row in table.cells:
        if any(c.is_mid_section_header for c in row):
            mid = next(c for c in row if c.is_mid_section_header)
            rows.append(f"  #{mid.text}")
            continue

        pairs: list[str] = []
        for i, cell in enumerate(row):
            if cell.text:
                key = headers[i] if i < len(headers) else f"col{i}"
                val = cell.text.replace(",", "\\,")
                pairs.append(f"{key}:{val}")
        rows.append(f"  {{{','.join(pairs)}}}")

    count = sum(1 for r in rows if not r.strip().startswith("#"))
    header_line = f"{name}[{count}]:"
    return "\n".join([header_line] + rows)
