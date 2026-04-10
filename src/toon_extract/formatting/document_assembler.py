"""Assemble the final document output: section-structured TOON + Markdown.

When sections are detected, output is organized by section hierarchy.
When no sections are found, falls back to flat interleaving by reading order.
"""

from __future__ import annotations

from ..config import ExtractionConfig
from ..models import Section, TableGrid, TextBlock
from .toon_encoder import encode_table


def assemble_document(
    text_blocks: list[TextBlock],
    tables: list[tuple[TableGrid, str, float]],
    config: ExtractionConfig,
    sections: list[Section] | None = None,
) -> str:
    """Produce the final document string.

    If sections are provided, output is organized by section hierarchy.
    Otherwise, falls back to flat reading-order interleaving.

    Args:
        text_blocks: All text blocks.
        tables: (TableGrid, toon_name, sort_key) tuples.
        config: Extraction configuration.
        sections: Parsed section tree (optional).

    Returns:
        The full document as a string.
    """
    if sections:
        return _assemble_by_sections(sections, config)
    return _assemble_flat(text_blocks, tables, config)


# ---------------------------------------------------------------------------
# Section-structured assembly
# ---------------------------------------------------------------------------

def _assemble_by_sections(
    sections: list[Section],
    config: ExtractionConfig,
) -> str:
    """Assemble document organized by section hierarchy."""
    parts: list[str] = []

    for section in sections:
        section_output = _render_section(section, config)
        if section_output.strip():
            parts.append(section_output)

    return "\n\n".join(parts)


def _render_section(section: Section, config: ExtractionConfig, depth: int = 0) -> str:
    """Render a single section and its children recursively.

    Section heading uses markdown heading levels based on section depth.
    Tables within the section are rendered as TOON.
    Text is rendered as markdown.
    Children are rendered recursively with increased depth.
    """
    parts: list[str] = []

    # Section heading — use markdown heading level (## for top-level, ### for children, etc.)
    heading_level = min(depth + 2, 6)  # Start at ## to leave # for document title
    heading_prefix = "#" * heading_level
    parts.append(f"{heading_prefix} {section.number} {section.title}")

    # Collect section's own content (text + tables) in reading order
    content_entries: list[tuple[float, str]] = []

    for tb in section.text_blocks:
        sort_key = tb.page_num * 10000 + tb.bbox.top
        # Strip the heading line from the text if it's the same block
        text = tb.text.strip()
        if text:
            content_entries.append((sort_key, text))

    for table, name, sort_key in section.tables:
        toon_str = encode_table(table, name)
        if config.include_confidence_comments:
            toon_str = f"# confidence: {table.confidence:.2f}\n{toon_str}"
        content_entries.append((sort_key, toon_str))

    # Sort by reading order
    content_entries.sort(key=lambda e: e[0])

    for _, content in content_entries:
        parts.append(content)

    # Render children recursively
    for child in section.children:
        child_output = _render_section(child, config, depth=depth + 1)
        if child_output.strip():
            parts.append(child_output)

    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# Flat assembly (fallback when no sections detected)
# ---------------------------------------------------------------------------

def _assemble_flat(
    text_blocks: list[TextBlock],
    tables: list[tuple[TableGrid, str, float]],
    config: ExtractionConfig,
) -> str:
    """Flat interleaving of text and tables by reading order (original behavior)."""
    entries: list[tuple[float, str]] = []

    for tb in text_blocks:
        sort_key = tb.page_num * 10000 + tb.bbox.top
        entries.append((sort_key, tb.text))

    for table, name, sort_y in tables:
        toon_str = encode_table(table, name)
        if config.include_confidence_comments:
            toon_str = f"# confidence: {table.confidence:.2f}\n{toon_str}"
        entries.append((sort_y, toon_str))

    entries.sort(key=lambda e: e[0])

    parts: list[str] = []
    for _, content in entries:
        parts.append(content)

    return "\n\n".join(parts)
