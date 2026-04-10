"""Core data structures for the PDF extraction pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Union


# ---------------------------------------------------------------------------
# Bounding box
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BBox:
    """Axis-aligned bounding box in PDF coordinate space (origin top-left)."""

    x0: float
    top: float
    x1: float
    bottom: float

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.bottom - self.top

    def near_page_bottom(self, page_height: float, margin: float = 30.0) -> bool:
        return self.bottom >= page_height - margin

    def near_page_top(self, margin: float = 50.0) -> bool:
        return self.top <= margin

    def contains(self, other: BBox) -> bool:
        return (
            self.x0 <= other.x0
            and self.top <= other.top
            and self.x1 >= other.x1
            and self.bottom >= other.bottom
        )

    def overlaps(self, other: BBox) -> bool:
        return not (
            self.x1 < other.x0
            or other.x1 < self.x0
            or self.bottom < other.top
            or other.bottom < self.top
        )

    def vertical_center(self) -> float:
        return (self.top + self.bottom) / 2.0


# ---------------------------------------------------------------------------
# Border line (for border detection)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BorderLine:
    """A detected page border line."""

    x0: float
    y0: float
    x1: float
    y1: float
    orientation: str  # "horizontal" or "vertical"


# ---------------------------------------------------------------------------
# Cell-level
# ---------------------------------------------------------------------------

class CellSpan(Enum):
    NORMAL = auto()
    COLSPAN = auto()
    ROWSPAN = auto()
    BOTH = auto()


@dataclass
class Cell:
    """A single resolved table cell."""

    text: str
    row: int
    col: int
    rowspan: int = 1
    colspan: int = 1
    span_type: CellSpan = CellSpan.NORMAL
    is_header: bool = False
    is_mid_section_header: bool = False


# ---------------------------------------------------------------------------
# Raw extraction output (pre-merge)
# ---------------------------------------------------------------------------

@dataclass
class RawTableData:
    """Direct output from camelot before post-processing."""

    grid: list[list[str | None]]
    bbox: BBox
    page_num: int
    col_positions: list[float]
    row_positions: list[float]
    extraction_method: str  # "lattice" or "stream"
    accuracy: float = 0.0
    has_overspill: bool = False


# ---------------------------------------------------------------------------
# Resolved table (post-merge, post-clean)
# ---------------------------------------------------------------------------

@dataclass
class TableGrid:
    """Fully resolved table ready for TOON encoding."""

    cells: list[list[Cell]]       # data rows (excluding header rows)
    headers: list[list[Cell]]     # header row(s)
    col_count: int
    source_pages: list[int]
    bbox_per_page: dict[int, BBox] = field(default_factory=dict)
    confidence: float = 1.0
    name_hint: str = ""


# ---------------------------------------------------------------------------
# Document structure
# ---------------------------------------------------------------------------

class BlockType(Enum):
    TEXT = auto()
    TABLE = auto()


@dataclass
class TextBlock:
    """A contiguous block of non-table text (markdown-formatted)."""

    text: str
    bbox: BBox
    page_num: int
    block_type: BlockType = BlockType.TEXT


@dataclass
class PageContent:
    """All extracted content from a single page, ordered by y-position."""

    page_num: int
    page_width: float
    page_height: float
    blocks: list[Union[TextBlock, RawTableData]]  # ordered top-to-bottom


@dataclass
class Section:
    """A document section identified by hierarchical numbering (e.g., 2.4.1).

    Sections form a tree: section 2.4 has children 2.4.1, 2.4.2, etc.
    Content (text blocks and tables) is assigned to the section it falls within.
    """

    number: str               # e.g., "2.4.1"
    title: str                # e.g., "Requirements Analysis"
    level: int                # depth: 1 for "2", 2 for "2.4", 3 for "2.4.1"
    page_num: int             # page where the heading was found
    sort_key: float           # page_num * 10000 + bbox.top for ordering
    text_blocks: list[TextBlock] = field(default_factory=list)
    tables: list[tuple[TableGrid, str, float]] = field(default_factory=list)  # (grid, name, sort_key)
    children: list[Section] = field(default_factory=list)

    def is_parent_of(self, other_number: str) -> bool:
        """Check if this section is a parent of the given section number.

        E.g., "2.4" is parent of "2.4.1", "2.4.1.1", but not "2.5" or "3.1".
        """
        return other_number.startswith(self.number + ".")

    def has_subsections(self) -> bool:
        return len(self.children) > 0

    def all_descendants(self) -> list[Section]:
        """Return all descendants (children, grandchildren, etc.) in order."""
        result: list[Section] = []
        for child in self.children:
            result.append(child)
            result.extend(child.all_descendants())
        return result


@dataclass
class Document:
    """Full document extraction result."""

    pages: list[PageContent]
    tables: list[TableGrid] = field(default_factory=list)
    text_blocks: list[TextBlock] = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)
