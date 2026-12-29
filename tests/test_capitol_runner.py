"""Tests for the chapter runner: canonical path and rewrite-on-retry."""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest
import typer

from scripts import capitol_runner
from scripts.config import Settings


class FakeProjectManager:
    """Minimal stand-in for LibriScribe's ProjectManagerAgent."""

    writes = 0
    project_dir: Path | None = None

    def __init__(self, llm_client=None):
        pass

    def load_project_data(self, project_name):
        self.project_knowledge_base = types.SimpleNamespace(llm_provider="fake", model="writer")

    def initialize_llm_client(self, provider, model):
        pass

    def write_and_review_chapter(self, ch):
        type(self).writes += 1
        self.project_dir.mkdir(parents=True, exist_ok=True)
        (self.project_dir / f"chapter_{ch}.md").write_text(
            f"# Chapter {ch}\n\n" + "fresh draft " * 20, encoding="utf-8"
        )

    def checkpoint(self):
        pass


@pytest.fixture
def fake_libriscribe(monkeypatch, tmp_path):
    FakeProjectManager.writes = 0
    FakeProjectManager.project_dir = tmp_path / "libriscribe" / "novel"

    main_module = types.ModuleType("libriscribe.main")
    main_module.typer = typer

    project_manager_module = types.ModuleType("libriscribe.agents.project_manager")
    project_manager_module.ProjectManagerAgent = FakeProjectManager

    agents_module = types.ModuleType("libriscribe.agents")
    agents_module.project_manager = project_manager_module

    libriscribe_module = types.ModuleType("libriscribe")
    libriscribe_module.main = main_module
    libriscribe_module.agents = agents_module

    for name, module in {
        "libriscribe": libriscribe_module,
        "libriscribe.main": main_module,
        "libriscribe.agents": agents_module,
        "libriscribe.agents.project_manager": project_manager_module,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)

    return Settings(
        base_dir=tmp_path / "base",
        proj_dir=tmp_path / "canonical",
        project_name="novel",
        openrouter_api_key="test",
    )


def test_copies_libriscribe_output_to_canonical_path(fake_libriscribe, tmp_path):
    writer = capitol_runner.write_chapter(3, "novel", settings=fake_libriscribe)

    assert writer == "fake/writer"
    target = tmp_path / "canonical" / "chapters" / "chapter_03.md"
    assert target.exists()
    assert "fresh draft" in target.read_text(encoding="utf-8")
    assert FakeProjectManager.writes == 1


def test_reuses_existing_chapter_without_rewrite(fake_libriscribe, tmp_path):
    target = tmp_path / "canonical" / "chapters" / "chapter_04.md"
    target.parent.mkdir(parents=True)
    target.write_text("existing draft " * 20, encoding="utf-8")

    capitol_runner.write_chapter(4, "novel", settings=fake_libriscribe)

    assert FakeProjectManager.writes == 0
    assert target.read_text(encoding="utf-8").startswith("existing draft")


def test_force_rewrite_replaces_rejected_chapter(fake_libriscribe, tmp_path):
    target = tmp_path / "canonical" / "chapters" / "chapter_05.md"
    target.parent.mkdir(parents=True)
    target.write_text("rejected draft " * 20, encoding="utf-8")

    capitol_runner.write_chapter(5, "novel", force_rewrite=True, settings=fake_libriscribe)

    assert FakeProjectManager.writes == 1
    assert "fresh draft" in target.read_text(encoding="utf-8")
