"""Shared test fixtures.

Provides an isolated ``Settings`` rooted at a temporary directory, plus a
trivial text loader. Registering that loader in a test is itself a check that
the format extension point works without touching pipeline code.
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import (  # noqa: E402
    BehaviourConfig,
    ExcelConfig,
    ExtractionConfig,
    LoggingConfig,
    PathConfig,
    Settings,
)
from extractors.loaders.base import (  # noqa: E402
    LOADERS,
    DocumentLoader,
    LoadedDocument,
    PageContent,
)
from utils.helpers import sha256_file  # noqa: E402


class TextLoader(DocumentLoader):
    """Minimal ``.txt`` loader: one page per blank-line-separated block."""

    name = "text"

    @property
    def extensions(self) -> frozenset[str]:
        return frozenset({".txt"})

    def load(self, path: Path, config: ExtractionConfig) -> LoadedDocument:
        # A deliberate landmine for the error-containment tests: an *unexpected*
        # exception type, not one of the framework's own.
        if "explode" in path.name:
            raise RuntimeError("simulated loader crash")

        blocks = path.read_text(encoding="utf-8").split("\n\n")
        return LoadedDocument(
            path=path,
            display_name=path.name,
            media_type="text/plain",
            pages=[PageContent(number=i, text=b) for i, b in enumerate(blocks, start=1)],
            sha256=sha256_file(path),
        )


@pytest.fixture(scope="session", autouse=True)
def _register_text_loader() -> None:
    """Register the test loader once, tolerating repeated collection."""
    if "text" not in LOADERS:
        LOADERS.register(TextLoader.name, TextLoader())


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Settings rooted at a temporary directory, safe for destructive tests."""
    paths = PathConfig(
        project_root=tmp_path,
        incomplete_dir=tmp_path / "Results" / "Incomplete",
        complete_dir=tmp_path / "Results" / "Complete",
        individual_excel_dir=tmp_path / "Results" / "Individual Excels",
        master_excel_path=tmp_path / "Results" / "Master_Results.xlsx",
        logs_dir=tmp_path / "Logs",
        run_logs_dir=tmp_path / "Logs" / "runs",
        state_dir=tmp_path / "Logs" / "state",
    )
    paths.ensure_directories()

    return Settings(
        paths=paths,
        extraction=ExtractionConfig(
            supported_extensions=frozenset({".txt", ".pdf"}), min_text_chars=1
        ),
        excel=ExcelConfig(),
        logging=replace(LoggingConfig(), jsonl_enabled=False),
        behaviour=BehaviourConfig(),
    )


@pytest.fixture
def make_document(settings: Settings):
    """Write a document into the Incomplete directory and return its path."""

    def _make(name: str, content: str = "hello world") -> Path:
        path = settings.paths.incomplete_dir / name
        path.write_text(content, encoding="utf-8")
        return path

    return _make


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: runs the whole pipeline over the real corpus")
