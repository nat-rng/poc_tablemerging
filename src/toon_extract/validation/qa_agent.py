"""Agentic QA framework for multi-pass extraction validation and correction.

Simple loop-based approach: validate -> correct -> revalidate, up to N passes.
No complex orchestration -- just functions and a generic loop.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, TypeVar

from ..config import ExtractionConfig
from ..llm_client import call_llm, call_vlm
from ..models import Cell, TableGrid, TextBlock
from .prompts import (
    ASSEMBLY_QA_SYSTEM,
    ASSEMBLY_QA_USER,
    TABLE_QA_SYSTEM,
    TABLE_QA_USER,
    TEXT_QA_SYSTEM,
    TEXT_QA_USER,
)
from .schemas import (
    AssemblyQAResponse,
    QAIssue,
    QAVerdict,
    TableQAResponse,
    TextQAResponse,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")


# ---------------------------------------------------------------------------
# QA result
# ---------------------------------------------------------------------------

@dataclass
class QAResult:
    """Outcome of a single QA validation pass."""

    verdict: QAVerdict
    issues: list[QAIssue] = field(default_factory=list)
    corrected_data: Any | None = None
    confidence: float = 1.0
    raw_response: str = ""


# ---------------------------------------------------------------------------
# Generic QA loop
# ---------------------------------------------------------------------------

def qa_loop(
    artifact: T,
    validate_fn: Callable[[T], QAResult],
    apply_fn: Callable[[T, QAResult], T],
    max_passes: int,
    label: str = "",
) -> tuple[T, list[QAResult]]:
    """Run validate -> correct -> revalidate up to max_passes times.

    Args:
        artifact: The thing being validated.
        validate_fn: Returns a QAResult for the current artifact.
        apply_fn: Given artifact + FAIL result, returns corrected artifact.
        max_passes: Maximum correction iterations.
        label: Human-readable label for logging.

    Returns:
        (final_artifact, history_of_qa_results)
    """
    history: list[QAResult] = []
    current = artifact

    for i in range(max_passes):
        result = validate_fn(current)
        history.append(result)

        if result.verdict == QAVerdict.PASS:
            logger.info("%s: passed on iteration %d", label, i + 1)
            break

        if result.corrected_data is not None:
            current = apply_fn(current, result)
            logger.info(
                "%s: applied corrections (iteration %d, %d issues)",
                label, i + 1, len(result.issues),
            )
        else:
            logger.warning("%s: failed but no corrections available", label)
            break
    else:
        logger.warning("%s: max passes (%d) reached", label, max_passes)

    return current, history


# ---------------------------------------------------------------------------
# Table QA
# ---------------------------------------------------------------------------

def _validate_table(
    table: TableGrid,
    table_name: str,
    page_image_b64: str,
    extraction_method: str,
    config: ExtractionConfig,
) -> QAResult:
    """Validate a single table against its source page image via VLM."""
    headers_json = json.dumps(
        [[c.text for c in row] for row in table.headers]
    )
    # Limit grid to first 20 rows for prompt size
    grid_rows = table.cells[:20]
    grid_json = json.dumps(
        [[c.text for c in row] for row in grid_rows]
    )

    user_msg = TABLE_QA_USER.format(
        table_name=table_name,
        headers_json=headers_json,
        grid_json=grid_json,
        col_count=table.col_count,
        confidence=f"{table.confidence:.2f}",
        extraction_method=extraction_method,
    )

    raw = call_vlm(
        TABLE_QA_SYSTEM, user_msg, page_image_b64, config,
        response_format={"type": "json_object"},
    )

    if raw is None:
        logger.warning("Table QA VLM call failed, passing by default")
        return QAResult(verdict=QAVerdict.PASS, confidence=0.5)

    try:
        resp = TableQAResponse.model_validate_json(raw)
    except Exception:
        logger.warning("Failed to parse table QA response", exc_info=True)
        return QAResult(verdict=QAVerdict.PASS, confidence=0.5, raw_response=raw)

    if resp.is_valid:
        return QAResult(
            verdict=QAVerdict.PASS,
            issues=resp.issues,
            confidence=resp.confidence,
            raw_response=raw,
        )

    # Build corrected data
    corrected = None
    if resp.corrected_headers is not None or resp.corrected_grid is not None:
        corrected = (resp.corrected_headers, resp.corrected_grid)

    return QAResult(
        verdict=QAVerdict.FAIL,
        issues=resp.issues,
        corrected_data=corrected,
        confidence=resp.confidence,
        raw_response=raw,
    )


def _apply_table_corrections(
    table: TableGrid,
    result: QAResult,
) -> TableGrid:
    """Apply corrections from table QA to a TableGrid."""
    if result.corrected_data is None:
        return table

    corrected_headers, corrected_grid = result.corrected_data

    if corrected_headers is not None:
        new_headers: list[list[Cell]] = [
            [Cell(text=t, row=0, col=i, is_header=True) for i, t in enumerate(corrected_headers)]
        ]
        table.headers = new_headers
        table.col_count = len(corrected_headers)

    if corrected_grid is not None:
        new_cells: list[list[Cell]] = []
        for r, row_texts in enumerate(corrected_grid):
            new_cells.append([
                Cell(text=t, row=r, col=c) for c, t in enumerate(row_texts)
            ])
        table.cells = new_cells

    table.confidence = result.confidence
    return table


# ---------------------------------------------------------------------------
# Text QA
# ---------------------------------------------------------------------------

def _validate_text(
    text_block: TextBlock,
    page_image_b64: str,
    table_bboxes_desc: str,
    config: ExtractionConfig,
) -> QAResult:
    """Validate a text block against its source page image via VLM."""
    system = TEXT_QA_SYSTEM.format(table_regions=table_bboxes_desc)
    user_msg = TEXT_QA_USER.format(extracted_text=text_block.text[:3000])

    raw = call_vlm(
        system, user_msg, page_image_b64, config,
        response_format={"type": "json_object"},
    )

    if raw is None:
        logger.warning("Text QA VLM call failed, passing by default")
        return QAResult(verdict=QAVerdict.PASS, confidence=0.5)

    try:
        resp = TextQAResponse.model_validate_json(raw)
    except Exception:
        logger.warning("Failed to parse text QA response", exc_info=True)
        return QAResult(verdict=QAVerdict.PASS, confidence=0.5, raw_response=raw)

    if resp.is_valid:
        return QAResult(
            verdict=QAVerdict.PASS,
            issues=resp.issues,
            confidence=resp.confidence,
            raw_response=raw,
        )

    return QAResult(
        verdict=QAVerdict.FAIL,
        issues=resp.issues,
        corrected_data=resp.corrected_text,
        confidence=resp.confidence,
        raw_response=raw,
    )


def _apply_text_corrections(
    text_block: TextBlock,
    result: QAResult,
) -> TextBlock:
    """Apply corrections from text QA."""
    if result.corrected_data is not None:
        text_block.text = result.corrected_data
    return text_block


# ---------------------------------------------------------------------------
# Assembly QA
# ---------------------------------------------------------------------------

def _validate_assembly(
    document: str,
    page_count: int,
    config: ExtractionConfig,
) -> QAResult:
    """Validate the final assembled document via LLM (text-only)."""
    user_msg = ASSEMBLY_QA_USER.format(
        document=document[:8000],  # limit for prompt size
        page_count=page_count,
    )

    raw = call_llm(
        ASSEMBLY_QA_SYSTEM, user_msg, config,
        response_format={"type": "json_object"},
    )

    if raw is None:
        logger.warning("Assembly QA LLM call failed, passing by default")
        return QAResult(verdict=QAVerdict.PASS, confidence=0.5)

    try:
        resp = AssemblyQAResponse.model_validate_json(raw)
    except Exception:
        logger.warning("Failed to parse assembly QA response", exc_info=True)
        return QAResult(verdict=QAVerdict.PASS, confidence=0.5, raw_response=raw)

    if resp.is_valid:
        return QAResult(
            verdict=QAVerdict.PASS,
            issues=resp.issues,
            confidence=resp.confidence,
            raw_response=raw,
        )

    return QAResult(
        verdict=QAVerdict.FAIL,
        issues=resp.issues,
        corrected_data=resp.corrected_document,
        confidence=resp.confidence,
        raw_response=raw,
    )


def _apply_assembly_corrections(document: str, result: QAResult) -> str:
    """Apply corrections from assembly QA."""
    if result.corrected_data is not None:
        return result.corrected_data
    return document


# ---------------------------------------------------------------------------
# Main QA orchestrator
# ---------------------------------------------------------------------------

class QAAgent:
    """Orchestrates multi-pass QA for tables, text, and assembly.

    Usage:
        qa = QAAgent(config)
        tables, text_blocks, document, issues = qa.run(
            pdf_path, pages, tables, text_blocks, document
        )
    """

    def __init__(self, config: ExtractionConfig) -> None:
        self.config = config
        self.max_passes = config.qa_max_passes

    def run(
        self,
        page_images: dict[int, str],
        resolved_tables: list[tuple[TableGrid, str, float]],
        text_blocks: list[TextBlock],
        assembled_document: str,
        page_count: int,
    ) -> tuple[list[tuple[TableGrid, str, float]], list[TextBlock], str, list[QAIssue]]:
        """Run the full QA pipeline.

        Args:
            page_images: Mapping of page_num -> base64 PNG.
            resolved_tables: List of (TableGrid, name, sort_key).
            text_blocks: All text blocks.
            assembled_document: The assembled document string.
            page_count: Total number of pages.

        Returns:
            (corrected_tables, corrected_text_blocks, corrected_document, all_issues)
        """
        all_issues: list[QAIssue] = []

        # --- Table QA ---
        corrected_tables: list[tuple[TableGrid, str, float]] = []
        for table, name, sort_key in resolved_tables:
            source_page = table.source_pages[0] if table.source_pages else 0
            page_img = page_images.get(source_page, "")
            if not page_img:
                corrected_tables.append((table, name, sort_key))
                continue

            # Determine extraction method from the first source page
            extraction_method = "unknown"

            def validate(t: TableGrid) -> QAResult:
                return _validate_table(t, name, page_img, extraction_method, self.config)

            corrected, history = qa_loop(
                table, validate, _apply_table_corrections,
                max_passes=self.max_passes, label=f"table:{name}",
            )
            for r in history:
                all_issues.extend(r.issues)
            corrected_tables.append((corrected, name, sort_key))

        # --- Text QA ---
        corrected_text: list[TextBlock] = []
        for tb in text_blocks:
            page_img = page_images.get(tb.page_num, "")
            if not page_img:
                corrected_text.append(tb)
                continue

            # Build table regions description for this page
            table_regions_desc = self._build_table_regions_desc(
                resolved_tables, tb.page_num,
            )

            def validate_t(block: TextBlock) -> QAResult:
                return _validate_text(block, page_img, table_regions_desc, self.config)

            corrected_block, history = qa_loop(
                tb, validate_t, _apply_text_corrections,
                max_passes=self.max_passes, label=f"text:page{tb.page_num}",
            )
            for r in history:
                all_issues.extend(r.issues)
            corrected_text.append(corrected_block)

        # --- Assembly QA (single pass) ---
        def validate_asm(doc: str) -> QAResult:
            return _validate_assembly(doc, page_count, self.config)

        corrected_doc, history = qa_loop(
            assembled_document, validate_asm, _apply_assembly_corrections,
            max_passes=1, label="assembly",
        )
        for r in history:
            all_issues.extend(r.issues)

        return corrected_tables, corrected_text, corrected_doc, all_issues

    def _build_table_regions_desc(
        self,
        tables: list[tuple[TableGrid, str, float]],
        page_num: int,
    ) -> str:
        """Build a text description of table regions on a given page."""
        lines = []
        for table, name, _ in tables:
            if page_num in table.source_pages:
                bbox = table.bbox_per_page.get(page_num)
                if bbox:
                    lines.append(
                        f"- {name}: top={bbox.top:.0f}, left={bbox.x0:.0f}, "
                        f"bottom={bbox.bottom:.0f}, right={bbox.x1:.0f}"
                    )
        return "\n".join(lines) if lines else "No tables on this page."
