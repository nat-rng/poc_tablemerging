"""Parse PDF table of contents (bookmarks/outlines) to map sections to page ranges.

Uses pypdfium2 to read the PDF's outline tree and extract:
- Section numbers and titles from bookmark labels
- Destination page indices for each bookmark
- Computed page ranges (from one bookmark's page to the next's)

This gives authoritative section-to-page mapping that can be used to:
1. Skip pages outside targeted sections (performance)
2. Provide accurate page ranges to the section parser
3. Enrich section tree with TOC-derived metadata
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

import pypdfium2 as pdfium

logger = logging.getLogger(__name__)

# Same pattern used in section_parser.py for consistency
_SECTION_NUM_RE = re.compile(
    r"^(\d+(?:\.\d+)*)"   # section number
    r"\.?\s+"              # optional trailing dot + whitespace
    r"(.+)$",             # title
)


@dataclass
class TOCEntry:
    """A single entry from the PDF's table of contents."""

    title: str               # full bookmark title (e.g., "2.4.1 Requirements")
    number: str              # extracted section number (e.g., "2.4.1") or ""
    section_title: str       # title without the number (e.g., "Requirements")
    level: int               # outline nesting level (0-based)
    page_index: int          # 0-based destination page
    page_end: int = -1       # last page of this section (computed)
    children: list[TOCEntry] = field(default_factory=list)


@dataclass
class TOCInfo:
    """Parsed table of contents with section-to-page mappings."""

    entries: list[TOCEntry]                  # flat list in document order
    tree: list[TOCEntry]                     # hierarchical (top-level entries with children)
    section_pages: dict[str, tuple[int, int]]  # section_number -> (page_start, page_end) inclusive
    total_pages: int


def parse_toc(pdf_path: str | Path) -> TOCInfo | None:
    """Parse the PDF's table of contents / bookmarks.

    Returns TOCInfo with section-to-page mappings, or None if the PDF
    has no outline/bookmarks.

    Args:
        pdf_path: Path to the PDF file.

    Returns:
        TOCInfo or None if no TOC is available.
    """
    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        total_pages = len(pdf)

        # Collect all bookmark entries
        raw_entries: list[TOCEntry] = []
        try:
            for item in pdf.get_toc():
                title = item.title or ""
                level = item.level - 1  # pypdfium2 uses 1-based levels
                page_idx = item.page_index if item.page_index is not None else 0

                # Try to extract section number from the title
                number = ""
                section_title = title.strip()
                m = _SECTION_NUM_RE.match(title.strip())
                if m:
                    number = m.group(1)
                    section_title = m.group(2).strip()

                raw_entries.append(TOCEntry(
                    title=title.strip(),
                    number=number,
                    section_title=section_title,
                    level=max(0, level),
                    page_index=max(0, page_idx),
                ))
        except Exception:
            logger.debug("Failed to read PDF TOC", exc_info=True)
            return None

        if not raw_entries:
            logger.info("PDF has no table of contents / bookmarks")
            return None

        logger.info("Parsed %d TOC entries from PDF", len(raw_entries))

        # Compute page_end for each entry:
        # A section's pages run from its page_index to the next entry's page_index - 1
        # (at the same or higher level), or to the end of the document.
        _compute_page_ranges(raw_entries, total_pages)

        # Build hierarchical tree
        tree = _build_toc_tree(raw_entries)

        # Build section_pages mapping (only for numbered entries)
        section_pages: dict[str, tuple[int, int]] = {}
        for entry in raw_entries:
            if entry.number:
                section_pages[entry.number] = (entry.page_index, entry.page_end)

        return TOCInfo(
            entries=raw_entries,
            tree=tree,
            section_pages=section_pages,
            total_pages=total_pages,
        )
    finally:
        pdf.close()


def _compute_page_ranges(entries: list[TOCEntry], total_pages: int) -> None:
    """Compute page_end for each TOC entry based on subsequent entries."""
    for i, entry in enumerate(entries):
        # Find the next entry at the same or higher (shallower) level
        page_end = total_pages - 1  # default: extends to end of document
        for j in range(i + 1, len(entries)):
            if entries[j].level <= entry.level:
                page_end = entries[j].page_index - 1
                break
        # Ensure page_end is at least page_index
        entry.page_end = max(entry.page_index, page_end)


def _build_toc_tree(entries: list[TOCEntry]) -> list[TOCEntry]:
    """Build parent-child tree from flat outline entries using level nesting."""
    if not entries:
        return []

    tree: list[TOCEntry] = []
    stack: list[TOCEntry] = []  # stack of ancestors

    for entry in entries:
        # Pop stack until we find the parent level
        while stack and stack[-1].level >= entry.level:
            stack.pop()

        if stack:
            stack[-1].children.append(entry)
        else:
            tree.append(entry)

        stack.append(entry)

    return tree


def parse_page_ranges(spec: str, total_pages: int) -> set[int]:
    """Parse a human-readable page range string into a set of 0-based page indices.

    Accepts comma-separated ranges and individual pages (1-based input):
        "1-5"       → {0, 1, 2, 3, 4}
        "1-5,8"     → {0, 1, 2, 3, 4, 7}
        "1-5,8,10-12" → {0, 1, 2, 3, 4, 7, 9, 10, 11}

    Args:
        spec: Page range specification string (1-based, inclusive).
        total_pages: Total number of pages in the PDF (for clamping).

    Returns:
        Set of 0-based page indices.
    """
    pages: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            bounds = part.split("-", 1)
            start = int(bounds[0].strip()) - 1  # convert to 0-based
            end = int(bounds[1].strip()) - 1
            pages.update(range(max(0, start), min(end + 1, total_pages)))
        else:
            idx = int(part.strip()) - 1
            if 0 <= idx < total_pages:
                pages.add(idx)
    return pages


def parse_toc_toon(toon_str: str, total_pages: int) -> TOCInfo | None:
    """Parse a TOC provided as TOON CSV into a TOCInfo structure.

    Accepts two formats:

    1. Full TOON header:
        toc[5]{section,title,page}:
          1,Introduction,1
          2,Background,5
          2.1,Related Work,8

    2. Bare CSV lines (section,title,page per line):
        1,Introduction,1
        2,Background,5
        2.1,Related Work,8

    Page numbers are 1-based in the input and converted to 0-based internally.

    Args:
        toon_str: The TOON/CSV string.
        total_pages: Total number of pages in the PDF.

    Returns:
        TOCInfo or None if parsing fails.
    """
    lines = toon_str.strip().splitlines()
    if not lines:
        return None

    # Strip TOON header line if present (e.g. "toc[5]{section,title,page}:")
    data_lines: list[str] = []
    header_re = re.compile(r"^\w+\[\d+[|]?\]\{[^}]*\}\s*:\s*$")
    for line in lines:
        stripped = line.strip()
        if not stripped or header_re.match(stripped):
            continue
        data_lines.append(stripped)

    if not data_lines:
        return None

    raw_entries: list[TOCEntry] = []
    for line in data_lines:
        # Parse CSV: section,title,page  (minimum 3 fields)
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 3:
            logger.warning("Skipping malformed TOC TOON line: %s", line)
            continue

        number = parts[0]
        title = parts[1]
        try:
            page_idx = int(parts[2]) - 1  # convert 1-based to 0-based
        except ValueError:
            logger.warning("Skipping TOC line with non-numeric page: %s", line)
            continue

        # Determine level from section number depth (e.g. "2.4.1" → level 2)
        level = number.count(".")

        section_title = title
        full_title = f"{number} {title}" if number else title

        raw_entries.append(TOCEntry(
            title=full_title,
            number=number,
            section_title=section_title,
            level=level,
            page_index=max(0, min(page_idx, total_pages - 1)),
        ))

    if not raw_entries:
        return None

    logger.info("Parsed %d TOC entries from TOON input", len(raw_entries))

    _compute_page_ranges(raw_entries, total_pages)
    tree = _build_toc_tree(raw_entries)

    section_pages: dict[str, tuple[int, int]] = {}
    for entry in raw_entries:
        if entry.number:
            section_pages[entry.number] = (entry.page_index, entry.page_end)

    return TOCInfo(
        entries=raw_entries,
        tree=tree,
        section_pages=section_pages,
        total_pages=total_pages,
    )


def resolve_page_range(
    toc: TOCInfo | None,
    target_sections: list[str],
    config_page_range: tuple[int, int] | None,
    total_pages: int,
) -> set[int]:
    """Determine which pages to process based on TOC and config.

    Combines three sources of page filtering:
    1. TOC section-to-page mapping (if TOC available + target_sections set)
    2. Manual page_range from config
    3. Full document (if neither is set)

    Args:
        toc: Parsed TOC info (may be None).
        target_sections: Section numbers to target (e.g., ["2.4"]).
        config_page_range: Manual (start, end) inclusive page range, or None.
        total_pages: Total number of pages in the PDF.

    Returns:
        Set of 0-based page indices to process.
    """
    all_pages = set(range(total_pages))

    # Start with full document or manual range
    if config_page_range is not None:
        start, end = config_page_range
        pages = set(range(max(0, start), min(end + 1, total_pages)))
        logger.info("Config page_range: pages %d-%d (%d pages)", start, end, len(pages))
    else:
        pages = all_pages

    # Further restrict by TOC section mapping if both TOC and targets are available
    if toc and target_sections:
        section_pages: set[int] = set()
        for target in target_sections:
            # Direct match
            if target in toc.section_pages:
                start, end = toc.section_pages[target]
                section_pages.update(range(start, end + 1))
            # Also include all subsections (e.g., target "2.4" includes "2.4.1", "2.4.1.1")
            for sec_num, (start, end) in toc.section_pages.items():
                if sec_num.startswith(target + "."):
                    section_pages.update(range(start, end + 1))

        if section_pages:
            pages = pages & section_pages
            logger.info(
                "TOC-filtered to %d pages for sections %s",
                len(pages), target_sections,
            )
        else:
            logger.warning(
                "No TOC entries match target_sections %s, using full page range",
                target_sections,
            )

    return pages


def enrich_sections_from_toc(
    toc: TOCInfo,
    sections: list,
) -> None:
    """Enrich parsed sections with authoritative page ranges from TOC.

    Updates Section objects in-place with TOC-derived page ranges when
    a matching section number is found in the TOC.

    Args:
        toc: Parsed TOC info.
        sections: List of Section objects (from section_parser).
    """
    for section in sections:
        if section.number in toc.section_pages:
            # The TOC gives us authoritative page boundaries
            # Store as metadata on the section (page_start is already page_num)
            toc_start, toc_end = toc.section_pages[section.number]
            if section.page_num != toc_start:
                logger.debug(
                    "Section %s: correcting page from %d to %d (from TOC)",
                    section.number, section.page_num, toc_start,
                )
                section.page_num = toc_start

        # Recurse into children
        if section.children:
            enrich_sections_from_toc(toc, section.children)
