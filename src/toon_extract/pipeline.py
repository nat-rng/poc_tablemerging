"""Six-phase extraction pipeline: the main orchestrator."""

from __future__ import annotations

import logging
from pathlib import Path

import pdfplumber

from .config import ExtractionConfig
from .extraction.page_parser import parse_page
from .formatting.document_assembler import assemble_document
from .merging.cell_merger import resolve_merged_cells
from .merging.cross_page import detect_table_groups, merge_grids
from .merging.header_cleaner import clean_repeated_headers
from .merging.split_row import repair_split_rows
from .models import PageContent, RawTableData, TableGrid, TextBlock
from .validation.llm_validator import (
    compute_confidence,
    suggest_table_name,
    validate_table,
)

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
    """Extract tables and text from a PDF, returning a TOON-formatted document.

    This is the main entry point for the extraction pipeline.

    Phases:
        1. Per-page extraction (tables + text)
        2. Cross-page table grouping
        3. Repeated header cleaning
        4. Split row repair
        5. Cell merge resolution + LLM validation
        6. TOON encoding + document assembly
    """
    if config is None:
        config = ExtractionConfig()

    pdf_path = Path(pdf_path)
    logger.info("Processing %s", pdf_path)

    # ── Phase 1: Per-page extraction ──────────────────────────────────────
    pages: list[PageContent] = []
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages):
            pc = parse_page(page, page_num=i, config=config)
            pages.append(pc)

    logger.info("Extracted %d pages", len(pages))

    # ── Phase 2: Cross-page table grouping ────────────────────────────────
    table_groups = detect_table_groups(pages, config)

    # ── Phase 3: Repeated header cleaning ─────────────────────────────────
    cleaned_groups = [clean_repeated_headers(g, config) for g in table_groups]

    # ── Phase 4: Split row repair ─────────────────────────────────────────
    repaired_groups = [repair_split_rows(g) for g in cleaned_groups]

    # Merge fragments into single RawTableData per group
    merged_raw: list[RawTableData] = [merge_grids(g) for g in repaired_groups]

    # ── Phase 5: Cell merge resolution + LLM validation ───────────────────
    text_blocks = _collect_text_blocks(pages)
    resolved_tables: list[tuple[TableGrid, str, float]] = []

    for raw in merged_raw:
        # Compute confidence before resolution
        confidence = compute_confidence(raw.grid)

        # Determine source pages
        source_pages = list({frag.page_num for g in repaired_groups for frag in g if frag is raw})
        if not source_pages:
            source_pages = [raw.page_num]

        # Resolve merged cells
        table = resolve_merged_cells(raw.grid, source_pages, raw.bbox)
        table.confidence = confidence

        # LLM validation for low-confidence tables
        context_before, context_after = _get_surrounding_context(
            text_blocks, raw.page_num, raw.bbox.top
        )
        table = validate_table(table, context_before, context_after, config)

        # Skip tables below minimum confidence
        if table.confidence < config.min_table_confidence:
            logger.warning(
                "Skipping table on page %d (confidence %.2f < %.2f)",
                raw.page_num, table.confidence, config.min_table_confidence,
            )
            continue

        # Suggest a name
        name = suggest_table_name(table, context_before, context_after, config)
        table.name_hint = name

        sort_key = raw.page_num * 10000 + raw.bbox.top
        resolved_tables.append((table, name, sort_key))

    logger.info("Resolved %d table(s)", len(resolved_tables))

    # ── Phase 6: TOON encoding + document assembly ────────────────────────
    result = assemble_document(text_blocks, resolved_tables, config)

    logger.info("Document assembly complete (%d chars)", len(result))
    return result
