"""Command-line interface for toon-extract."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .config import ExtractionConfig
from .pipeline import extract_document


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="toon-extract",
        description="Extract tables and text from PDFs into TOON format.",
    )
    parser.add_argument("input", type=Path, help="Path to the input PDF file")
    parser.add_argument(
        "-o", "--output", type=Path, default=None,
        help="Output file path (default: stdout)",
    )
    parser.add_argument(
        "--no-llm", action="store_true",
        help="Disable LLM-based validation (pure deterministic mode)",
    )
    parser.add_argument(
        "--model", type=str, default=None,
        help="LLM model to use (litellm model string)",
    )
    parser.add_argument(
        "--confidence-comments", action="store_true",
        help="Include confidence score comments in output",
    )
    parser.add_argument(
        "--debug", action="store_true",
        help="Enable debug logging",
    )
    parser.add_argument(
        "--min-confidence", type=float, default=0.3,
        help="Minimum confidence to include a table (default: 0.3)",
    )

    args = parser.parse_args(argv)

    # Configure logging
    level = logging.DEBUG if args.debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(name)s %(levelname)s: %(message)s",
        stream=sys.stderr,
    )

    # Build config
    config = ExtractionConfig()
    if args.no_llm:
        config.llm_enabled = False
    if args.model:
        config.llm_model = args.model
    if args.confidence_comments:
        config.include_confidence_comments = True
    config.min_table_confidence = args.min_confidence

    # Validate input
    if not args.input.exists():
        print(f"Error: file not found: {args.input}", file=sys.stderr)
        sys.exit(1)

    # Run extraction
    result = extract_document(args.input, config)

    # Output
    if args.output:
        args.output.write_text(result, encoding="utf-8")
        print(f"Written to {args.output}", file=sys.stderr)
    else:
        print(result)


if __name__ == "__main__":
    main()
