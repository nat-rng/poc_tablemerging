"""Global configuration for the extraction pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ExtractionConfig:
    # --- table detection ---
    max_strategy_attempts: int = 3
    table_snap_tolerance: float = 4.0
    table_join_tolerance: float = 4.0
    text_min_words_vertical: int = 3
    text_min_words_horizontal: int = 1

    # --- cross-page merging ---
    cross_page_column_tolerance: float = 5.0
    page_margin_tolerance: float = 30.0
    page_top_margin_tolerance: float = 50.0

    # --- header cleaning ---
    header_similarity_threshold: float = 0.85
    max_header_rows_to_check: int = 3

    # --- confidence & LLM ---
    llm_enabled: bool = True
    llm_model: str = "anthropic/claude-sonnet-4-20250514"
    llm_timeout: float = 30.0
    llm_max_retries: int = 2
    llm_validation_threshold: float = 0.7
    llm_temperature: float = 0.0
    min_table_confidence: float = 0.3

    # --- TOON output ---
    prefer_pipe_delimiter: bool = False
    include_confidence_comments: bool = False

    # --- page border cleaning ---
    border_line_margin: float = 10.0  # lines within this margin of page edge are borders
