"""LLM-based validation and correction via litellm."""

from __future__ import annotations

import json
import logging

import litellm

from ..config import ExtractionConfig
from ..models import Cell, CellSpan, TableGrid
from .prompts import (
    TABLE_NAMING_SYSTEM,
    TABLE_NAMING_USER,
    TABLE_VALIDATION_SYSTEM,
    TABLE_VALIDATION_USER,
)
from .schemas import TableNameResponse, TableValidationResponse

logger = logging.getLogger(__name__)


def _call_llm(
    system: str,
    user: str,
    config: ExtractionConfig,
    response_model: type | None = None,
) -> str | None:
    """Make an LLM call via litellm. Returns raw content string or None on failure."""
    kwargs: dict = {
        "model": config.llm_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": config.llm_temperature,
        "max_tokens": 4096,
        "timeout": config.llm_timeout,
    }

    # Use JSON mode for structured output
    if response_model is not None:
        kwargs["response_format"] = {"type": "json_object"}

    for attempt in range(config.llm_max_retries + 1):
        try:
            response = litellm.completion(**kwargs)
            content = response.choices[0].message.content
            return content
        except Exception:
            logger.warning(
                "LLM call failed (attempt %d/%d)",
                attempt + 1, config.llm_max_retries + 1,
                exc_info=True,
            )
    return None


# ---------------------------------------------------------------------------
# Confidence scoring
# ---------------------------------------------------------------------------

def compute_confidence(grid: list[list[str | None]]) -> float:
    """Heuristic confidence score for a raw table grid."""
    if not grid or not grid[0]:
        return 0.0

    n_cols = len(grid[0])
    n_rows = len(grid)
    score = 1.0

    # Penalize inconsistent column counts
    col_counts = [len(row) for row in grid]
    if len(set(col_counts)) > 1:
        score -= 0.3

    # Penalize high None density (suggests merge issues or bad extraction)
    total_cells = n_rows * n_cols
    none_count = sum(1 for row in grid for c in row if c is None)
    none_ratio = none_count / total_cells if total_cells > 0 else 0
    if none_ratio > 0.5:
        score -= 0.3
    elif none_ratio > 0.3:
        score -= 0.15

    # Penalize very few rows (might be a false positive)
    if n_rows < 2:
        score -= 0.2

    return max(0.0, min(1.0, score))


# ---------------------------------------------------------------------------
# Table validation
# ---------------------------------------------------------------------------

def validate_table(
    table: TableGrid,
    context_before: str,
    context_after: str,
    config: ExtractionConfig,
) -> TableGrid:
    """Validate and optionally correct a table using the LLM.

    Returns the (possibly corrected) TableGrid.
    Falls back to the original table on any LLM failure.
    """
    if not config.llm_enabled:
        return table

    if table.confidence >= config.llm_validation_threshold:
        logger.debug("Table confidence %.2f >= threshold, skipping LLM", table.confidence)
        return table

    # Serialize for the prompt
    headers_json = json.dumps(
        [[c.text for c in row] for row in table.headers]
    )
    grid_json = json.dumps(
        [[c.text for c in row] for row in table.cells]
    )

    issues: list[str] = []
    if table.confidence < 0.5:
        issues.append("Very low extraction confidence")

    user_msg = TABLE_VALIDATION_USER.format(
        headers_json=headers_json,
        grid_json=grid_json,
        context_before=context_before[:500],
        context_after=context_after[:500],
        issues="; ".join(issues) if issues else "None",
        confidence=f"{table.confidence:.2f}",
    )

    raw = _call_llm(TABLE_VALIDATION_SYSTEM, user_msg, config, TableValidationResponse)
    if raw is None:
        logger.warning("LLM validation failed, using raw extraction")
        return table

    try:
        result = TableValidationResponse.model_validate_json(raw)
    except Exception:
        logger.warning("Failed to parse LLM response, using raw extraction", exc_info=True)
        return table

    if result.is_valid and result.corrected_grid is None:
        table.confidence = max(table.confidence, result.confidence)
        return table

    # Apply corrections
    if result.corrected_headers is not None:
        new_headers: list[list[Cell]] = []
        for row_texts in [result.corrected_headers]:
            new_headers.append([
                Cell(text=t, row=0, col=i, is_header=True)
                for i, t in enumerate(row_texts)
            ])
        table.headers = new_headers
        table.col_count = len(result.corrected_headers)

    if result.corrected_grid is not None:
        new_cells: list[list[Cell]] = []
        for r, row_texts in enumerate(result.corrected_grid):
            new_cells.append([
                Cell(text=t, row=r, col=c)
                for c, t in enumerate(row_texts)
            ])
        table.cells = new_cells

    # Mark mid-section headers
    for idx in result.mid_section_headers:
        if 0 <= idx < len(table.cells):
            for cell in table.cells[idx]:
                cell.is_mid_section_header = True

    table.confidence = result.confidence
    logger.info("LLM corrected table (confidence: %.2f)", result.confidence)
    return table


# ---------------------------------------------------------------------------
# Table naming
# ---------------------------------------------------------------------------

def suggest_table_name(
    table: TableGrid,
    context_before: str,
    context_after: str,
    config: ExtractionConfig,
) -> str:
    """Ask the LLM for a concise TOON array name. Falls back to 'table'."""
    if not config.llm_enabled:
        return "table"

    headers_text = ", ".join(
        c.text for row in table.headers for c in row if c.text
    )
    user_msg = TABLE_NAMING_USER.format(
        headers=headers_text,
        context_before=context_before[:200],
        context_after=context_after[:200],
    )

    raw = _call_llm(TABLE_NAMING_SYSTEM, user_msg, config, TableNameResponse)
    if raw is None:
        return "table"

    try:
        result = TableNameResponse.model_validate_json(raw)
        name = result.name.strip()
        # Sanitize: ensure valid identifier, camelCase
        if name and name[0].isalpha() and name.isidentifier():
            return name
    except Exception:
        pass

    return "table"
