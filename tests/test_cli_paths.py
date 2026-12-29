"""End-to-end tests of the real CLI paths (check, chapter, build, verify) on a fixture project."""

from __future__ import annotations

import json
import sys
import types
import zipfile
from pathlib import Path

import pytest
from typer.testing import CliRunner

from scripts import canon_check, cli
from scripts.init_project import create_project

runner = CliRunner()
CHAPTER_TEXT = (
    "The candles burned low while the rain kept time against the glass. "
    "She counted the beats and waited for the door to open. "
) * 45  # >1000 words


class FakeReviewer:
    model_name = "fake/reviewer"

    def check(self, prompt: str) -> tuple[str, str]:
        return json.dumps({"pass": True, "violations": []}), self.model_name


class FakeKnowledgeBase:
    def __init__(self):
        self.dynamic_questions: dict[str, str] = {}

    @classmethod
    def load_from_file(cls, path: str):
        return cls()

    def save_to_file(self, path: str) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(
            json.dumps({"dynamic_questions": self.dynamic_questions}), encoding="utf-8"
        )


class FakeProjectManager:
    writes = 0
    project_dir: Path | None = None

    def __init__(self, llm_client=None):
        self.project_knowledge_base = types.SimpleNamespace(llm_provider="fake", model="writer")

    def load_project_data(self, project_name):
        pass

    def initialize_llm_client(self, provider, model):
        pass

    def write_and_review_chapter(self, ch):
        type(self).writes += 1
        assert self.project_dir is not None
        self.project_dir.mkdir(parents=True, exist_ok=True)
        (self.project_dir / f"chapter_{ch:02d}.md").write_text(CHAPTER_TEXT, encoding="utf-8")

    def checkpoint(self):
        pass


@pytest.fixture
def fixture_project(tmp_path, monkeypatch):
    """Create a fresh project via init_project and point the CLI at it."""
    proj = create_project("fixture_novel", tmp_path, "Fixture Novel", num_chapters=1)
    env = proj / ".env"
    env.write_text(
        env.read_text(encoding="utf-8")
        + "\nGOOGLE_AI_STUDIO_API_KEY=test\nOPENROUTER_API_KEY=test\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("ROMAN_PIPELINE_TEST_MODE", raising=False)
    monkeypatch.setenv("ROMAN_PIPELINE_ENV_FILE", str(env))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(canon_check, "select_reviewers", lambda writer, settings: [FakeReviewer()])
    return proj


@pytest.fixture
def fake_libriscribe(monkeypatch, fixture_project):
    FakeProjectManager.writes = 0
    FakeProjectManager.project_dir = fixture_project / "chapters"

    main_module = types.ModuleType("libriscribe.main")
    pm_module = types.ModuleType("libriscribe.agents.project_manager")
    pm_module.ProjectManagerAgent = FakeProjectManager
    agents_module = types.ModuleType("libriscribe.agents")
    agents_module.project_manager = pm_module
    kb_module = types.ModuleType("libriscribe.knowledge_base")
    kb_module.ProjectKnowledgeBase = FakeKnowledgeBase
    libriscribe_module = types.ModuleType("libriscribe")
    libriscribe_module.main = main_module
    libriscribe_module.agents = agents_module
    libriscribe_module.knowledge_base = kb_module

    for name, module in {
        "libriscribe": libriscribe_module,
        "libriscribe.main": main_module,
        "libriscribe.agents": agents_module,
        "libriscribe.agents.project_manager": pm_module,
        "libriscribe.knowledge_base": kb_module,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    return fixture_project


def test_check_refuses_missing_chapter(fixture_project):
    result = runner.invoke(cli.app, ["check", "1"])

    assert result.exit_code == 1
    assert not (fixture_project / "verdicts" / "canon_verdict_ch1.json").exists()


def test_chapter_check_build_verify_real_paths(fake_libriscribe):
    # Real chapter path: sync → write → canon check → verdict
    result = runner.invoke(cli.app, ["chapter", "1"])
    assert result.exit_code == 0, result.output

    ch = fake_libriscribe / "chapters" / "chapter_01.md"
    assert ch.exists()
    assert FakeProjectManager.writes == 1
    verdict = json.loads((fake_libriscribe / "verdicts" / "canon_verdict_ch1.json").read_text())
    assert verdict["pass"] is True
    assert verdict["reviewer"] == "fake/reviewer"
    assert verdict["text_sha256"] is not None

    # Real check path on the chapter just written
    result = runner.invoke(cli.app, ["check", "1", "--writer", "fake/writer"])
    assert result.exit_code == 0, result.output

    # Real build path: manuscript, formatted copy, EPUB
    result = runner.invoke(cli.app, ["build"])
    assert result.exit_code == 0, result.output
    assert (fake_libriscribe / "manuscript.md").exists()
    assert (fake_libriscribe / "manuscript_official.md").exists()
    epub = fake_libriscribe / "publish" / "Fixture_Novel.epub"
    assert epub.exists()
    with zipfile.ZipFile(epub) as z:
        assert "OEBPS/ch01.xhtml" in z.namelist()

    # Real verify path: struct + build + epub + review
    result = runner.invoke(cli.app, ["verify", "--check", "all"])
    assert result.exit_code == 0, result.output
    assert "ALL OK" in result.output


def test_verify_detects_stale_verdict(fake_libriscribe):
    assert runner.invoke(cli.app, ["chapter", "1"]).exit_code == 0

    ch = fake_libriscribe / "chapters" / "chapter_01.md"
    ch.write_text(CHAPTER_TEXT + "\nOne extra sentence changes the hash.\n", encoding="utf-8")

    result = runner.invoke(cli.app, ["verify", "--check", "review"])
    assert result.exit_code == 1
    assert "stale verdict" in result.output
