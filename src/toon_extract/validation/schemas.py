"""Pydantic models for structured LLM output."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Table validation (existing)
# ---------------------------------------------------------------------------

class TableValidationResponse(BaseModel):
    """LLM response for table structure validation."""

    is_valid: bool = Field(description="Whether the table structure is correct as-is")
    corrected_headers: list[str] | None = Field(
        default=None,
        description="Corrected header strings, or null if headers are fine",
    )
    corrected_grid: list[list[str]] | None = Field(
        default=None,
        description="Corrected 2D cell grid, or null if grid is fine",
    )
    mid_section_headers: list[int] = Field(
        default_factory=list,
        description="Row indices (0-based, in the data grid) that are mid-section headers",
    )
    issues_found: list[str] = Field(
        default_factory=list,
        description="Descriptions of structural problems found",
    )
    confidence: float = Field(
        default=1.0,
        description="Confidence in the correction (0.0 to 1.0)",
    )


class BorderlessTableDetection(BaseModel):
    """LLM response for borderless table detection."""

    class DetectedTable(BaseModel):
        header_row: list[str]
        data_rows: list[list[str]]
        start_line: int
        end_line: int

    tables_found: list[DetectedTable] = Field(default_factory=list)
    confidence: float = Field(default=0.0)


class CrossPageMergeResponse(BaseModel):
    """LLM response for cross-page table merge validation."""

    is_continuation: bool
    repeated_header_rows: list[int] = Field(
        default_factory=list,
        description="Row indices in Table B that are repeated headers",
    )
    split_row: bool = Field(
        default=False,
        description="Whether last row of A and first row of B form a split row",
    )
    reasoning: str = ""


class TableNameResponse(BaseModel):
    """LLM response for TOON array name suggestion."""

    name: str = Field(description="camelCase array name for the table")


# ---------------------------------------------------------------------------
# QA agent schemas
# ---------------------------------------------------------------------------

class QAVerdict(str, Enum):
    """Outcome of a QA validation pass."""
    PASS = "pass"
    FAIL = "fail"


class QAIssue(BaseModel):
    """A single issue found during QA validation."""

    category: str = Field(description="e.g. column_count, merged_cell, hallucination, missing_content")
    severity: str = Field(description="error or warning")
    description: str
    location: str = Field(default="", description="e.g. row 3, col 2")


class TableQAResponse(BaseModel):
    """VLM response for table QA validation."""

    is_valid: bool
    issues: list[QAIssue] = Field(default_factory=list)
    corrected_headers: list[str] | None = None
    corrected_grid: list[list[str]] | None = None
    confidence: float = 1.0


class TextQAResponse(BaseModel):
    """VLM response for text extraction QA."""

    is_valid: bool
    issues: list[QAIssue] = Field(default_factory=list)
    corrected_text: str | None = None
    confidence: float = 1.0


class AssemblyQAResponse(BaseModel):
    """LLM response for final document assembly QA."""

    is_valid: bool
    issues: list[QAIssue] = Field(default_factory=list)
    corrected_document: str | None = None
    confidence: float = 1.0
