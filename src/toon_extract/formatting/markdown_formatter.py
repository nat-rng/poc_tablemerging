"""Clean and format markdown text from VLM extraction."""

from __future__ import annotations

import re

from ..models import BBox, TextBlock


def clean_vlm_markdown(raw_text: str) -> str:
    """Clean up VLM-generated markdown.

    Handles common VLM output artifacts:
    - Removes wrapping code fences (```markdown ... ```)
    - Normalizes excessive blank lines
    - Strips leading/trailing whitespace
    """
    text = raw_text.strip()

    # Remove wrapping code fences
    if text.startswith("```"):
        lines = text.split("\n")
        # Remove first line (```markdown or ```)
        lines = lines[1:]
        # Remove last line if it's a closing fence
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    # Collapse 3+ consecutive blank lines into 2
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text


def split_into_blocks(
    markdown_text: str,
    page_num: int,
    text_strips: list[BBox],
) -> list[TextBlock]:
    """Split markdown text into TextBlock objects mapped to page regions.

    Uses the available text strips (non-table regions) to assign approximate
    bounding boxes. If there's only one strip, the entire text goes there.
    For multiple strips, splits the text proportionally by content volume.

    Args:
        markdown_text: Cleaned markdown text from VLM.
        page_num: Zero-based page number.
        text_strips: Available non-table regions on the page (sorted by y).

    Returns:
        List of TextBlock objects with approximate bboxes.
    """
    if not markdown_text.strip() or not text_strips:
        return []

    # If only one text region, put all text there
    if len(text_strips) == 1:
        return [
            TextBlock(
                text=markdown_text.strip(),
                bbox=text_strips[0],
                page_num=page_num,
            )
        ]

    # Split text by double-newline into paragraphs, then distribute
    # across strips proportionally by strip height
    paragraphs = [p.strip() for p in re.split(r"\n\n+", markdown_text) if p.strip()]

    if not paragraphs:
        return []

    # Calculate strip heights for proportional distribution
    total_height = sum(s.height for s in text_strips)
    if total_height <= 0:
        # Fallback: put everything in the first strip
        return [
            TextBlock(
                text=markdown_text.strip(),
                bbox=text_strips[0],
                page_num=page_num,
            )
        ]

    # Distribute paragraphs across strips by height proportion
    blocks: list[TextBlock] = []
    para_idx = 0

    for i, strip in enumerate(text_strips):
        if para_idx >= len(paragraphs):
            break

        # How many paragraphs should go in this strip
        proportion = strip.height / total_height
        n_paras = max(1, round(len(paragraphs) * proportion))

        # Last strip gets all remaining paragraphs
        if i == len(text_strips) - 1:
            chunk = paragraphs[para_idx:]
        else:
            chunk = paragraphs[para_idx : para_idx + n_paras]

        if chunk:
            blocks.append(
                TextBlock(
                    text="\n\n".join(chunk),
                    bbox=strip,
                    page_num=page_num,
                )
            )
            para_idx += len(chunk)

    return blocks
