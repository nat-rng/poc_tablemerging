"""Runner script for the toon-extract pipeline.

Configure endpoints and paths here, then run:
    python run.py
"""

import logging
from pathlib import Path

from toon_extract import ExtractionConfig, extract_document

# ── Logging ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s: %(message)s",
    datefmt="%H:%M:%S",
)

# ── Configuration ────────────────────────────────────────────────────────
config = ExtractionConfig(
    # VLM endpoint (vision model for text extraction + QA)
    vlm_endpoint="http://placeholder:8000/v1/chat/completions",
    vlm_model="placeholder-vlm-model",

    # LLM endpoint (text model for validation + naming)
    llm_endpoint="http://placeholder:8000/v1/chat/completions",
    llm_model="placeholder-llm-model",

    # Optional API key (sent as Bearer token)
    api_key="",

    # QA settings
    qa_enabled=True,
    qa_max_passes=2,

    # Table detection
    camelot_accuracy_threshold=50.0,
    prefer_lattice=True,

    # Section filtering — empty list means extract all sections.
    # Set to e.g. ["2.4"] to only extract section 2.4 and its
    # subsections (2.4.1, 2.4.1.1, etc.)
    target_sections=[],

    # Page range — restrict which pages to extract.
    # Accepts a string "1-5,8,10-12" (1-based) or tuple (0, 4) (0-based inclusive).
    # Combined with target_sections + TOC for precise scoping.
    # page_range="1-20",

    # TOC as TOON CSV — supply a table of contents when the PDF has no bookmarks.
    # Used with target_sections to resolve section → page mappings.
    # toc="toc[3]{section,title,page}:\n  1,Introduction,1\n  2,Method,5\n  2.1,Data,8",
    # Or bare CSV:
    # toc="1,Introduction,1\n2,Method,5\n2.1,Data,8",
)

# ── Input ────────────────────────────────────────────────────────────────
PDF_PATH = Path("path/to/your/document.pdf")
OUTPUT_PATH = Path("output.toon.md")

# ── Run ──────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    result = extract_document(PDF_PATH, config)

    # Write output
    OUTPUT_PATH.write_text(result, encoding="utf-8")
    print(f"Output written to {OUTPUT_PATH} ({len(result)} chars)")
