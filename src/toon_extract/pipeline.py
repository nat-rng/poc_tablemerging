"""Extraction pipeline: the main orchestrator.

Phases:
    1. Get page dimensions (pdfium)
    2. Per-page extraction (camelot tables + VLM text)
    3. Overspill detection and absorption
    4. Cross-page table grouping
    5. Repeated header cleaning
    6. Split row repair + grid merging
    7. Cell merge resolution + confidence scoring + LLM validation + naming
    8. Section parsing + hierarchical structuring
    9. Agentic QA loop (optional)
   10. Document assembly (section-structured Markdown + TOON)
"""

from __future__ import annotations

import logging
from pathlib import Path

from .config import ExtractionConfig
from .extraction.page_parser import parse_page
from .extraction.page_renderer import get_page_dimensions, render_page
from .extraction.toc_parser import (
    parse_page_ranges,
    parse_toc,
    parse_toc_toon,
    resolve_page_range,
)
from .formatting.document_assembler import assemble_document
from .formatting.section_parser import filter_sections, parse_sections
from .merging.cell_merger import resolve_merged_cells
from .merging.cross_page import detect_table_groups, merge_grids
from .merging.header_cleaner import clean_repeated_headers
from .merging.overspill_handler import detect_and_absorb_overspill
from .merging.split_row import repair_split_rows
from .models import PageContent, RawTableData, Section, TableGrid, TextBlock
from .validation.llm_validator import (
    compute_confidence,
    suggest_table_name,
    validate_table,
)
from .validation.qa_agent import QAAgent

logger = logging.getLogger(__name__)


def _collect_text_blocks(pages: list[PageContent]) -> list[TextBlock]:
    """Gather all TextBlock objects across pages."""
    blocks: list[TextBlock] = []
    for pc in pages:
        for b in pc.blocks:
            if isinstance(b, TextBlock):
                blocks.append(b)
    return blocks


def _get_surrounding_context(
    text_blocks: list[TextBlock],
    table_page: int,
    table_top: float,
) -> tuple[str, str]:
    """Get text before and after a table for LLM context."""
    before_parts: list[str] = []
    after_parts: list[str] = []
    sort_key = table_page * 10000 + table_top

    for tb in text_blocks:
        tb_key = tb.page_num * 10000 + tb.bbox.top
        if tb_key < sort_key:
            before_parts.append(tb.text)
        else:
            after_parts.append(tb.text)

    return (
        "\n".join(before_parts[-2:]) if before_parts else "",
        "\n".join(after_parts[:2]) if after_parts else "",
    )


def extract_document(
    pdf_path: str | Path,
    config: ExtractionConfig | None = None,
) -> str:
    """Extract tables and text from a PDF, returning section-structured output.

    Output is organized by document sections (if section numbering is detected).
    Tables are rendered as comma-separated TOON, text as Markdown.
    Sections can be filtered via config.target_sections.

    This is the main entry point for the extraction pipeline.
    """
    if config is None:
        config = ExtractionConfig()

    pdf_path = Path(pdf_path)
    logger.info("Processing %s", pdf_path)

    # ── Phase 1: Get page dimensions + resolve page range ─────────────────
    page_dims = get_page_dimensions(pdf_path)
    total_pages = len(page_dims)
    logger.info("PDF has %d pages", total_pages)

    # Build TOC: prefer user-supplied TOON TOC, fall back to PDF bookmarks
    toc = None
    if config.toc:
        toc = parse_toc_toon(config.toc, total_pages)
        if toc:
            logger.info("Using user-supplied TOON TOC (%d entries)", len(toc.entries))
    if toc is None:
        toc = parse_toc(pdf_path)

    # Resolve which pages to process from TOC + explicit page ranges
    config_page_range: tuple[int, int] | None = None
    if isinstance(config.page_range, str):
        target_pages = parse_page_ranges(config.page_range, total_pages)
    elif isinstance(config.page_range, tuple):
        config_page_range = config.page_range
        target_pages = None  # let resolve_page_range handle it
    else:
        target_pages = None

    if target_pages is None:
        target_pages = resolve_page_range(
            toc, config.target_sections, config_page_range, total_pages,
        )

    logger.info("Processing %d / %d pages", len(target_pages), total_pages)

    # ── Phase 2: Per-page extraction (camelot + VLM) ─────────────────────
    pages: list[PageContent] = []
    for i, (pw, ph) in enumerate(page_dims):
        if i not in target_pages:
            # Insert empty PageContent to preserve page indexing
            pages.append(PageContent(page_num=i, page_width=pw, page_height=ph, blocks=[]))
            continue
        pc = parse_page(pdf_path, page_num=i, page_width=pw, page_height=ph, config=config)
        pages.append(pc)

    logger.info("Extracted %d pages (skipped %d)", len(target_pages), total_pages - len(target_pages))

    # ── Phase 3: Overspill detection ─────────────────────────────────────
    pages = detect_and_absorb_overspill(pages)

    # ── Phase 4: Cross-page table grouping ───────────────────────────────
    table_groups = detect_table_groups(pages, config)

    # ── Phase 5: Repeated header cleaning ────────────────────────────────
    cleaned_groups = [clean_repeated_headers(g, config) for g in table_groups]

    # ── Phase 6: Split row repair + merge ────────────────────────────────
    repaired_groups = [repair_split_rows(g) for g in cleaned_groups]
    merged_raw: list[RawTableData] = [merge_grids(g) for g in repaired_groups]

    # ── Phase 7: Cell merge + confidence + validation + naming ───────────
    text_blocks = _collect_text_blocks(pages)
    resolved_tables: list[tuple[TableGrid, str, float]] = []

    for raw in merged_raw:
        confidence = compute_confidence(raw.grid)

        source_pages = list({frag.page_num for g in repaired_groups for frag in g if frag is raw})
        if not source_pages:
            source_pages = [raw.page_num]

        table = resolve_merged_cells(raw.grid, source_pages, raw.bbox)
        table.confidence = confidence

        context_before, context_after = _get_surrounding_context(
            text_blocks, raw.page_num, raw.bbox.top
        )
        table = validate_table(table, context_before, context_after, config)

        if table.confidence < config.min_table_confidence:
            logger.warning(
                "Skipping table on page %d (confidence %.2f < %.2f)",
                raw.page_num, table.confidence, config.min_table_confidence,
            )
            continue

        name = suggest_table_name(table, context_before, context_after, config)
        table.name_hint = name

        sort_key = raw.page_num * 10000 + raw.bbox.top
        resolved_tables.append((table, name, sort_key))

    logger.info("Resolved %d table(s)", len(resolved_tables))

    # ── Phase 8: Section parsing ─────────────────────────────────────────
    sections = parse_sections(text_blocks, resolved_tables)

    # Enrich sections with TOC page ranges if available
    if toc and sections:
        from .extraction.toc_parser import enrich_sections_from_toc
        enrich_sections_from_toc(toc, sections)

    if sections and config.target_sections:
        sections = filter_sections(sections, config.target_sections)
        logger.info(
            "Filtered to %d section(s) matching targets: %s",
            len(sections), config.target_sections,
        )

    # ── Phase 9: Document assembly ───────────────────────────────────────
    result = assemble_document(text_blocks, resolved_tables, config, sections=sections or None)

    # ── Phase 10: Agentic QA (optional) ──────────────────────────────────
    if config.qa_enabled:
        logger.info("Running agentic QA (%d max passes)", config.qa_max_passes)

        page_images: dict[int, str] = {}
        for i in range(len(page_dims)):
            try:
                page_images[i] = render_page(pdf_path, i, config.page_dpi)
            except Exception:
                logger.warning("Failed to render page %d for QA", i, exc_info=True)

        qa = QAAgent(config)
        resolved_tables, text_blocks, result, qa_issues = qa.run(
            page_images=page_images,
            resolved_tables=resolved_tables,
            text_blocks=text_blocks,
            assembled_document=result,
            page_count=len(page_dims),
        )

        if qa_issues:
            logger.info("QA found %d issue(s)", len(qa_issues))

        # Re-assemble with corrected data
        if sections:
            # Re-parse sections with corrected content
            sections = parse_sections(text_blocks, resolved_tables)
            if config.target_sections:
                sections = filter_sections(sections, config.target_sections)
        result = assemble_document(text_blocks, resolved_tables, config, sections=sections or None)

    logger.info("Document assembly complete (%d chars)", len(result))
    return result
