"""LLM prompt templates for table validation and correction."""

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

TABLE_NAMING_SYSTEM = """\
You suggest concise, camelCase array names for tables in TOON notation.
Examples: "lineItems", "employees", "quarterlyRevenue", "productSpecs".
Use the headers and surrounding text to pick a descriptive name."""

TABLE_NAMING_USER = """\
Headers: {headers}
Context before: "{context_before}"
Context after: "{context_after}"

Suggest a camelCase array name. Respond with valid JSON: {{"name": "suggestedName"}}"""
