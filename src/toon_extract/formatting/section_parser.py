"""Parse document sections from extracted text and build a section tree.

Detects hierarchical section numbering (e.g., 1, 1.1, 1.1.1, 2.4.1.1)
from extracted markdown text blocks and organizes all content (text + tables)
into a tree of Section objects.
"""

from __future__ import annotations

import logging
import re
from typing import Union

from ..models import BBox, RawTableData, Section, TableGrid, TextBlock

logger = logging.getLogger(__name__)

# Matches section numbering at the start of a line/heading.
# Examples: "1 ", "1.2 ", "2.4.1 ", "10.3.2.1 ", "1. ", "2.4. "
# Also matches markdown headings like "# 1.2 Title" or "## 2.4.1 Title"
SECTION_PATTERN = re.compile(
    r"^(?:#{1,6}\s+)?"          # optional markdown heading prefix
    r"(\d+(?:\.\d+)*)"          # section number (1, 1.2, 1.2.3, etc.)
    r"\.?\s+"                   # optional trailing dot + required whitespace
    r"(.+?)$",                  # section title (rest of line)
    re.MULTILINE,
)


def _section_level(number: str) -> int:
    """Compute the depth level of a section number.

    "1" -> 1, "1.2" -> 2, "1.2.3" -> 3, etc.
    """
    return number.count(".") + 1


def _extract_headings(text_blocks: list[TextBlock]) -> list[dict]:
    """Scan text blocks for section headings.

    Returns a list of dicts with keys:
        number, title, level, page_num, sort_key, text_block_idx, match_start
    Sorted by document order (sort_key).
    """
    headings: list[dict] = []

    for idx, tb in enumerate(text_blocks):
        sort_key = tb.page_num * 10000 + tb.bbox.top
        for match in SECTION_PATTERN.finditer(tb.text):
            number = match.group(1)
            title = match.group(2).strip()
            # Skip things like dates (2024.01.15) or version numbers
            # by requiring title to have at least 2 non-digit characters
            alpha_chars = sum(1 for c in title if c.isalpha())
            if alpha_chars < 2:
                continue
            headings.append({
                "number": number,
                "title": title,
                "level": _section_level(number),
                "page_num": tb.page_num,
                "sort_key": sort_key,
                "text_block_idx": idx,
                "match_start": match.start(),
            })

    # Sort by document order
    headings.sort(key=lambda h: (h["sort_key"], h["match_start"]))
    return headings


def parse_sections(
    text_blocks: list[TextBlock],
    tables: list[tuple[TableGrid, str, float]],
) -> list[Section]:
    """Parse extracted content into a hierarchical section tree.

    1. Scan text blocks for section headings (numbered patterns)
    2. Create Section objects for each heading
    3. Assign text blocks and tables to their containing section
    4. Build parent-child relationships based on section numbering

    Args:
        text_blocks: All extracted text blocks, ordered by position.
        tables: All resolved tables as (TableGrid, name, sort_key) tuples.

    Returns:
        List of top-level Section objects (with children populated).
    """
    headings = _extract_headings(text_blocks)

    if not headings:
        logger.info("No section headings found in document")
        return []

    logger.info("Found %d section heading(s): %s",
                len(headings), [h["number"] for h in headings])

    # Create flat list of sections
    sections: list[Section] = []
    for h in headings:
        sections.append(Section(
            number=h["number"],
            title=h["title"],
            level=h["level"],
            page_num=h["page_num"],
            sort_key=h["sort_key"],
        ))

    # Assign content to sections based on position.
    # Content between heading N and heading N+1 belongs to section N.
    _assign_content(sections, text_blocks, tables)

    # Build the tree (parent-child relationships)
    tree = _build_tree(sections)

    logger.info("Built section tree: %d top-level section(s)", len(tree))
    return tree


def _assign_content(
    sections: list[Section],
    text_blocks: list[TextBlock],
    tables: list[tuple[TableGrid, str, float]],
) -> None:
    """Assign text blocks and tables to the section they fall within.

    Each piece of content goes to the section whose heading immediately
    precedes it in document order.
    """
    if not sections:
        return

    # Build sort keys for section boundaries
    section_keys = [(s.sort_key, s) for s in sections]

    # Assign text blocks
    for tb in text_blocks:
        tb_key = tb.page_num * 10000 + tb.bbox.top
        owner = _find_owning_section(section_keys, tb_key)
        if owner is not None:
            # Don't re-add the heading line itself as content
            # (it's already captured in section.title)
            owner.text_blocks.append(tb)

    # Assign tables
    for table_tuple in tables:
        _, _, sort_key = table_tuple
        owner = _find_owning_section(section_keys, sort_key)
        if owner is not None:
            owner.tables.append(table_tuple)


def _find_owning_section(
    section_keys: list[tuple[float, Section]],
    content_key: float,
) -> Section | None:
    """Find the section that owns a piece of content at the given sort key.

    The owner is the last section whose heading comes at or before the content.
    """
    owner: Section | None = None
    for key, section in section_keys:
        if key <= content_key:
            owner = section
        else:
            break
    return owner


def _build_tree(sections: list[Section]) -> list[Section]:
    """Build parent-child hierarchy from a flat list of sections.

    Uses section numbering: "2.4" is parent of "2.4.1", "2.4.1" is parent
    of "2.4.1.1", etc.

    Returns top-level sections (those with no parent).
    """
    if not sections:
        return []

    # Map number -> section for quick lookup
    by_number: dict[str, Section] = {s.number: s for s in sections}
    top_level: list[Section] = []

    for section in sections:
        parent_number = _parent_number(section.number)
        if parent_number and parent_number in by_number:
            by_number[parent_number].children.append(section)
        else:
            top_level.append(section)

    return top_level


def _parent_number(number: str) -> str | None:
    """Get the parent section number.

    "2.4.1" -> "2.4", "2.4" -> "2", "2" -> None
    """
    parts = number.rsplit(".", 1)
    if len(parts) == 2:
        return parts[0]
    return None


def filter_sections(
    sections: list[Section],
    target_numbers: list[str],
) -> list[Section]:
    """Filter sections to only include targets and their descendants.

    If target is "2.4", returns section 2.4 with all its children
    (2.4.1, 2.4.1.1, etc.). If a section is text-only (no subsections),
    returns just that section.

    Args:
        sections: Top-level section tree.
        target_numbers: Section numbers to include (e.g., ["2.4", "3.1"]).

    Returns:
        Filtered list of sections matching targets.
    """
    if not target_numbers:
        return sections  # No filter: return everything

    result: list[Section] = []
    for section in sections:
        matched = _collect_matching(section, target_numbers)
        result.extend(matched)
    return result


def _collect_matching(
    section: Section,
    targets: list[str],
) -> list[Section]:
    """Recursively collect sections that match any target or are descendants of targets."""
    result: list[Section] = []

    # Direct match
    if section.number in targets:
        # Include this section with all its descendants intact
        result.append(section)
        return result

    # Check if this section is a descendant of any target
    for target in targets:
        if section.number.startswith(target + "."):
            result.append(section)
            return result

    # Check if any target is a descendant of this section
    # (this section is an ancestor — recurse into children)
    has_matching_child = False
    for child in section.children:
        child_matches = _collect_matching(child, targets)
        if child_matches:
            has_matching_child = True
            result.extend(child_matches)

    return result
