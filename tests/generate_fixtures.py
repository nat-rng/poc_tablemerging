"""Generate test fixture PDFs programmatically using fpdf2."""

from __future__ import annotations

from pathlib import Path

from fpdf import FPDF

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def ensure_dir() -> None:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# 1. Simple bordered table
# ---------------------------------------------------------------------------

def create_simple_table_pdf(path: Path | None = None) -> Path:
    path = path or FIXTURES_DIR / "simple_table.pdf"
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)

    # Title text before table
    pdf.cell(0, 10, "Invoice Summary", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)

    # Table header
    col_widths = [60, 30, 35, 35]
    headers = ["Description", "Qty", "Unit Price", "Total"]

    pdf.set_font("Helvetica", "B", 10)
    for w, h in zip(col_widths, headers):
        pdf.cell(w, 8, h, border=1)
    pdf.ln()

    # Table data
    data = [
        ["Widget A", "10", "5.00", "50.00"],
        ["Widget B", "3", "12.50", "37.50"],
        ["Shipping", "1", "15.00", "15.00"],
    ]
    pdf.set_font("Helvetica", size=10)
    for row in data:
        for w, val in zip(col_widths, row):
            pdf.cell(w, 8, val, border=1)
        pdf.ln()

    # Text after table
    pdf.ln(5)
    pdf.set_font("Helvetica", size=12)
    pdf.cell(0, 10, "Total: $102.50", new_x="LMARGIN", new_y="NEXT")

    pdf.output(str(path))
    return path


# ---------------------------------------------------------------------------
# 2. Multi-page table with repeated headers
# ---------------------------------------------------------------------------

def create_multipage_table_pdf(path: Path | None = None) -> Path:
    path = path or FIXTURES_DIR / "multipage_table.pdf"
    pdf = FPDF()
    pdf.set_font("Helvetica", size=10)

    col_widths = [20, 60, 30, 30, 30]
    headers = ["ID", "Product", "Qty", "Price", "Total"]

    def write_header():
        pdf.set_font("Helvetica", "B", 10)
        for w, h in zip(col_widths, headers):
            pdf.cell(w, 8, h, border=1)
        pdf.ln()
        pdf.set_font("Helvetica", size=10)

    # Generate 50 rows across multiple pages
    pdf.add_page()
    pdf.cell(0, 10, "Product Catalog", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    write_header()

    for i in range(1, 51):
        # Check if we need a new page
        if pdf.get_y() > 260:
            pdf.add_page()
            write_header()  # repeated header

        row = [str(i), f"Product {i}", str(i * 2), f"{i * 1.5:.2f}", f"{i * 3.0:.2f}"]
        for w, val in zip(col_widths, row):
            pdf.cell(w, 8, val, border=1)
        pdf.ln()

    pdf.ln(5)
    pdf.cell(0, 10, "End of catalog.", new_x="LMARGIN", new_y="NEXT")

    pdf.output(str(path))
    return path


# ---------------------------------------------------------------------------
# 3. Table with merged cells (simulated via spanning)
# ---------------------------------------------------------------------------

def create_merged_cells_pdf(path: Path | None = None) -> Path:
    path = path or FIXTURES_DIR / "merged_cells.pdf"
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=10)

    pdf.cell(0, 10, "Quarterly Report", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    # Header row
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(40, 8, "Category", border=1)
    pdf.cell(50, 8, "Item", border=1)
    pdf.cell(35, 8, "Q1", border=1)
    pdf.cell(35, 8, "Q2", border=1)
    pdf.ln()

    pdf.set_font("Helvetica", size=10)

    # "Revenue" spanning 2 rows (simulated: first row has it, second row empty first col)
    pdf.cell(40, 8, "Revenue", border="LTR")
    pdf.cell(50, 8, "Product Sales", border=1)
    pdf.cell(35, 8, "1,200,000", border=1)
    pdf.cell(35, 8, "1,350,000", border=1)
    pdf.ln()

    pdf.cell(40, 8, "", border="LBR")  # empty = merged with above
    pdf.cell(50, 8, "Services", border=1)
    pdf.cell(35, 8, "800,000", border=1)
    pdf.cell(35, 8, "850,000", border=1)
    pdf.ln()

    # Mid-section header spanning all columns
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(160, 8, "Costs", border=1, align="C")
    pdf.ln()
    pdf.set_font("Helvetica", size=10)

    pdf.cell(40, 8, "Operating", border="LTR")
    pdf.cell(50, 8, "Materials", border=1)
    pdf.cell(35, 8, "400,000", border=1)
    pdf.cell(35, 8, "420,000", border=1)
    pdf.ln()

    pdf.cell(40, 8, "", border="LBR")
    pdf.cell(50, 8, "Labor", border=1)
    pdf.cell(35, 8, "600,000", border=1)
    pdf.cell(35, 8, "630,000", border=1)
    pdf.ln()

    pdf.output(str(path))
    return path


# ---------------------------------------------------------------------------
# 4. Borderless table (whitespace-aligned)
# ---------------------------------------------------------------------------

def create_borderless_table_pdf(path: Path | None = None) -> Path:
    path = path or FIXTURES_DIR / "borderless_table.pdf"
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Courier", size=10)  # monospace for alignment

    pdf.set_font("Helvetica", size=12)
    pdf.cell(0, 10, "Employee Directory", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)

    # Borderless table using tab-like spacing
    pdf.set_font("Courier", size=10)
    lines = [
        "Name                Department      Title              Salary",
        "Alice Johnson       Engineering     Senior Dev         120,000",
        "Bob Smith           Marketing       Manager            95,000",
        "Carol Davis         Engineering     Tech Lead          140,000",
        "Dave Wilson         Sales           Account Exec       85,000",
    ]
    for line in lines:
        pdf.cell(0, 7, line, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(5)
    pdf.set_font("Helvetica", size=12)
    pdf.cell(0, 10, "Updated: 2025-01-15", new_x="LMARGIN", new_y="NEXT")

    pdf.output(str(path))
    return path


# ---------------------------------------------------------------------------
# 5. Mixed content: text + multiple tables
# ---------------------------------------------------------------------------

def create_mixed_content_pdf(path: Path | None = None) -> Path:
    path = path or FIXTURES_DIR / "mixed_content.pdf"
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)

    pdf.multi_cell(0, 6, (
        "Annual Report 2024\n\n"
        "This document summarizes the financial performance for fiscal year 2024. "
        "Revenue grew by 15% year-over-year, driven primarily by new product launches."
    ))
    pdf.ln(5)

    # First table: Revenue
    pdf.set_font("Helvetica", "B", 10)
    cols = [50, 40, 40]
    for w, h in zip(cols, ["Source", "2023", "2024"]):
        pdf.cell(w, 8, h, border=1)
    pdf.ln()
    pdf.set_font("Helvetica", size=10)
    for row in [["Products", "500K", "600K"], ["Services", "300K", "330K"]]:
        for w, v in zip(cols, row):
            pdf.cell(w, 8, v, border=1)
        pdf.ln()

    pdf.ln(5)
    pdf.set_font("Helvetica", size=11)
    pdf.multi_cell(0, 6, (
        "Operating expenses were controlled effectively, with a 5% reduction "
        "in overhead costs compared to the previous year."
    ))
    pdf.ln(5)

    # Second table: Expenses
    pdf.set_font("Helvetica", "B", 10)
    for w, h in zip(cols, ["Category", "2023", "2024"]):
        pdf.cell(w, 8, h, border=1)
    pdf.ln()
    pdf.set_font("Helvetica", size=10)
    for row in [["Salaries", "200K", "210K"], ["Rent", "50K", "48K"], ["Marketing", "80K", "75K"]]:
        for w, v in zip(cols, row):
            pdf.cell(w, 8, v, border=1)
        pdf.ln()

    pdf.ln(5)
    pdf.set_font("Helvetica", size=11)
    pdf.cell(0, 10, "Conclusion: Strong year with positive outlook.", new_x="LMARGIN", new_y="NEXT")

    pdf.output(str(path))
    return path


# ---------------------------------------------------------------------------
# Generate all fixtures
# ---------------------------------------------------------------------------

def generate_all() -> None:
    ensure_dir()
    create_simple_table_pdf()
    create_multipage_table_pdf()
    create_merged_cells_pdf()
    create_borderless_table_pdf()
    create_mixed_content_pdf()
    print(f"Generated fixtures in {FIXTURES_DIR}")


if __name__ == "__main__":
    generate_all()
