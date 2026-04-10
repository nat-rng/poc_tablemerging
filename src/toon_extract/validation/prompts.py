"""LLM/VLM prompt templates for validation, correction, and QA."""

# ---------------------------------------------------------------------------
# Table validation (LLM, text-only)
# ---------------------------------------------------------------------------

TABLE_VALIDATION_SYSTEM = """\
You are a PDF table extraction validator. You receive raw extracted table data \
and must determine if the structure is correct, then fix any issues.

Rules:
- Column count MUST be consistent across all rows.
- Identify rows that are mid-section headers (category labels spanning all \
columns) and report their indices.
- Identify cells that appear incorrectly split or merged.
- Check that detected headers actually describe the data, not data rows \
mis-classified as headers.
- If the table is correct, set is_valid=true and leave corrected fields null.
- If corrections are needed, provide the full corrected grid/headers.
- Be conservative: only correct clear structural errors, not content."""

TABLE_VALIDATION_USER = """\
## Raw table extraction

**Headers:** {headers_json}

**Data grid (JSON):** {grid_json}

**Context before table:** {context_before}

**Context after table:** {context_after}

**Known extraction issues:** {issues}

**Extraction confidence:** {confidence}

Validate and correct this table structure. Respond with valid JSON matching \
the schema."""

# ---------------------------------------------------------------------------
# Borderless table detection
# ---------------------------------------------------------------------------

BORDERLESS_TABLE_SYSTEM = """\
You are analyzing text extracted from a PDF page that may contain borderless \
tables (tables without visible grid lines, aligned by whitespace).

Rules:
- A table has at least 2 columns and 2 data rows.
- Tabular data is distinguished from paragraph text by consistent columnar \
alignment across multiple rows.
- Return only tables you are confident about (confidence > 0.6).
- Preserve the exact cell text; do not paraphrase or infer missing values."""

BORDERLESS_TABLE_USER = """\
## Page text (with layout preserved)

{page_text}

Identify any tabular data in the text above. Respond with valid JSON matching \
the schema."""

# ---------------------------------------------------------------------------
# Cross-page merge validation
# ---------------------------------------------------------------------------

CROSS_PAGE_MERGE_SYSTEM = """\
You are validating whether two table fragments from consecutive PDF pages \
belong to the same logical table.

Rules:
- Tables are a continuation if they share the same column structure and the \
data flows logically.
- Repeated header rows in Table B should be identified by their index.
- A split row means the last row of Table A and the first data row of Table B \
together form one logical row (neither is complete on its own).
- Be conservative: if uncertain, say is_continuation=false."""

CROSS_PAGE_MERGE_USER = """\
## Table A (end of page {page_a})

**Headers:** {headers_a}

**Last 3 rows:**
{rows_a}

## Table B (start of page {page_b})

**Detected headers:** {headers_b}

**First 3 rows:**
{rows_b}

## Text between tables (page footer/header)
{between_text}

Determine if Table B continues Table A. Respond with valid JSON matching \
the schema."""

# ---------------------------------------------------------------------------
# Table naming
# ---------------------------------------------------------------------------

TABLE_NAMING_SYSTEM = """\
You suggest concise, camelCase array names for tables in TOON notation.
Examples: "lineItems", "employees", "quarterlyRevenue", "productSpecs".
Use the headers and surrounding text to pick a descriptive name."""

TABLE_NAMING_USER = """\
Headers: {headers}
Context before: "{context_before}"
Context after: "{context_after}"

Suggest a camelCase array name. Respond with valid JSON: {{"name": "suggestedName"}}"""

# ---------------------------------------------------------------------------
# QA Agent prompts
# ---------------------------------------------------------------------------

TABLE_QA_SYSTEM = """\
You are a PDF table extraction QA agent. You compare extracted table data \
against the source document page image to find extraction errors.

Check for these specific issues:
1. Column count: Does the number of columns match what's visible in the image?
2. Merged cells: Are there cells spanning multiple rows/columns in the image \
that aren't reflected in the extracted data?
3. Overspill: Is content from one cell bleeding into adjacent cells, or are \
cell values truncated?
4. Headers: Are the headers correct? Is a data row misclassified as header \
or vice versa?
5. Border artifacts: Are decorative page borders creating phantom rows or \
columns in the extraction?
6. Content accuracy: Do the cell values match what's visible in the image? \
Check the first few rows carefully.

If the table is correct, set is_valid=true.
If corrections are needed, provide the FULL corrected headers and/or grid.
Be conservative: only flag clear errors, not stylistic preferences.
Respond with valid JSON."""

TABLE_QA_USER = """\
## Extracted Table
**Name:** {table_name}
**Headers:** {headers_json}
**Data grid (first 20 rows):** {grid_json}
**Column count:** {col_count}
**Extraction confidence:** {confidence}
**Extraction method:** {extraction_method}

Compare this against the table visible in the attached page image. \
Respond with valid JSON."""

TEXT_QA_SYSTEM = """\
You are a PDF text extraction QA agent. You compare extracted text against \
the source document page image to verify accuracy.

Check for:
1. Hallucinated content: text in the extraction that does NOT appear in the image
2. Missing content: visible non-table text that was NOT extracted
3. Formatting: headings, lists, and paragraph structure should be preserved \
in the markdown output

Table regions on this page (these should NOT be in the text output):
{table_regions}

If the text is correct, set is_valid=true.
If corrections are needed, provide the full corrected text.
Respond with valid JSON."""

TEXT_QA_USER = """\
## Extracted Text (Markdown)
{extracted_text}

Compare this against the non-table text visible in the attached page image. \
Respond with valid JSON."""

ASSEMBLY_QA_SYSTEM = """\
You validate that an assembled document (text + TOON tables) is correctly \
ordered and complete.

Check for:
1. Reading order: content should flow in natural reading order
2. No duplication: content should not appear both as text AND inside a table
3. No missing content: all significant visible content should be represented

If the assembly is correct, set is_valid=true.
If corrections are needed, provide the full corrected document.
Respond with valid JSON."""

ASSEMBLY_QA_USER = """\
## Assembled Document
{document}

## Source Information
This document was extracted from a {page_count}-page PDF.

Validate the assembly. Respond with valid JSON."""
