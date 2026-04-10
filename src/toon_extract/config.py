"""Global configuration for the extraction pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ExtractionConfig:
    # --- LLM / VLM endpoints ---
    vlm_endpoint: str = "http://placeholder:8000/v1/chat/completions"
    llm_endpoint: str = "http://placeholder:8000/v1/chat/completions"
    vlm_model: str = "placeholder-vlm-model"
    llm_model: str = "placeholder-llm-model"
    api_key: str = ""
    llm_timeout: float = 60.0
    llm_max_retries: int = 2
    llm_temperature: float = 0.0
    llm_max_tokens: int = 32000

    # --- camelot table detection ---
    camelot_lattice_kwargs: dict = field(default_factory=dict)
    camelot_stream_kwargs: dict = field(default_factory=dict)
    camelot_accuracy_threshold: float = 50.0
    prefer_lattice: bool = True

    # --- cross-page merging ---
    cross_page_column_tolerance: float = 5.0
    page_margin_tolerance: float = 30.0
    page_top_margin_tolerance: float = 50.0

    # --- header cleaning ---
    header_similarity_threshold: float = 0.85
    max_header_rows_to_check: int = 3

    # --- confidence & validation ---
    llm_enabled: bool = True
    llm_validation_threshold: float = 0.7
    min_table_confidence: float = 0.3

    # --- agentic QA ---
    qa_enabled: bool = True
    qa_max_passes: int = 2

    # --- page range & section filtering ---
    # Accepts a tuple (start, end) inclusive 0-based, a string like "1-5,8,10-12"
    # (1-based, converted internally), or None for all pages.
    page_range: tuple[int, int] | str | None = None
    target_sections: list[str] = field(default_factory=list)  # e.g. ["2.4", "3.1"] — empty means all
    # TOC as TOON CSV — used when PDF has no bookmarks or to override them.
    # Format: "toc[N]{section,title,page}:\n  1,Introduction,1\n  2.1,Background,5\n  ..."
    # or bare CSV lines: "1,Introduction,1\n2.1,Background,5\n..."
    toc: str | None = None

    # --- TOON output ---
    prefer_pipe_delimiter: bool = False
    include_confidence_comments: bool = False

    # --- page border cleaning ---
    border_line_margin: float = 10.0
    border_area_ratio_threshold: float = 0.85
    border_inset: float = 5.0

    # --- page rendering ---
    page_dpi: int = 200
