"""Shared test fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

from generate_fixtures import (
    create_borderless_table_pdf,
    create_merged_cells_pdf,
    create_mixed_content_pdf,
    create_multipage_table_pdf,
    create_simple_table_pdf,
)


@pytest.fixture(scope="session")
def fixtures_dir(tmp_path_factory) -> Path:
    d = tmp_path_factory.mktemp("fixtures")
    return d


@pytest.fixture(scope="session")
def simple_table_pdf(fixtures_dir) -> Path:
    return create_simple_table_pdf(fixtures_dir / "simple_table.pdf")


@pytest.fixture(scope="session")
def multipage_table_pdf(fixtures_dir) -> Path:
    return create_multipage_table_pdf(fixtures_dir / "multipage_table.pdf")


@pytest.fixture(scope="session")
def merged_cells_pdf(fixtures_dir) -> Path:
    return create_merged_cells_pdf(fixtures_dir / "merged_cells.pdf")


@pytest.fixture(scope="session")
def borderless_table_pdf(fixtures_dir) -> Path:
    return create_borderless_table_pdf(fixtures_dir / "borderless_table.pdf")


@pytest.fixture(scope="session")
def mixed_content_pdf(fixtures_dir) -> Path:
    return create_mixed_content_pdf(fixtures_dir / "mixed_content.pdf")
