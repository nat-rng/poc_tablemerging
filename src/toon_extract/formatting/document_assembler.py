"""Assemble the final document output: interleave text blocks and TOON tables."""

from __future__ import annotations

from ..config import ExtractionConfig
from ..models import TableGrid, TextBlock
from .toon_encoder import encode_table


def assemble_document(
    text_blocks: list[TextBlock],
    tables: list[tuple[TableGrid, str, float]],  # (table, name, sort_key_y)
    config: ExtractionConfig,
) -> str:
    """Produce the final TOON document string.

    Args:
        text_blocks: All text blocks with their page/position info.
        tables: List of (TableGrid, toon_name, sort_position) tuples.
            sort_position is a float used to interleave tables with text
            in reading order (typically page_num * 10000 + bbox.top).
        config: Extraction configuration.

    Returns:
        The full document as a string with text and TOON-encoded tables.
    """
    # Build a unified ordered list of (sort_key, content_string)
    entries: list[tuple[float, str]] = []

    for tb in text_blocks:
        sort_key = tb.page_num * 10000 + tb.bbox.top
        entries.append((sort_key, tb.text))

    for table, name, sort_y in tables:
        toon_str = encode_table(table, name)
        if config.include_confidence_comments:
            toon_str = f"# confidence: {table.confidence:.2f}\n{toon_str}"
        entries.append((sort_y, toon_str))

    # Sort by reading order
    entries.sort(key=lambda e: e[0])

    # Join with blank lines between blocks
    parts: list[str] = []
    for _, content in entries:
        parts.append(content)

    return "\n\n".join(parts)
