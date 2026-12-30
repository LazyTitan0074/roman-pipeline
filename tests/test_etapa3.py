"""Tests for Etapa 3: --project, --json, and cost/token journal."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from scripts.cli import app
from scripts.logs import append_cost_entry, summarize_costs

runner = CliRunner()


def test_append_and_summarize_costs(tmp_path: Path) -> None:
    append_cost_entry(
        tmp_path,
        stage="canon_check",
        model="openrouter/model-a",
        prompt_tokens=100,
        completion_tokens=50,
        cost_usd=0.001,
        chapter=1,
    )
    append_cost_entry(
        tmp_path,
        stage="write",
        model="openrouter/model-b",
        prompt_tokens=200,
        completion_tokens=300,
        cost_usd=0.004,
        chapter=2,
    )

    total = summarize_costs(tmp_path)
    assert total["entries"] == 2
    assert total["prompt_tokens"] == 300
    assert total["completion_tokens"] == 350
    assert total["total_tokens"] == 650
    assert total["cost_usd"] == 0.005
    assert "openrouter/model-a" in total["by_model"]
    assert "openrouter/model-b" in total["by_model"]

    ch1 = summarize_costs(tmp_path, chapter=1)
    assert ch1["entries"] == 1
    assert ch1["total_tokens"] == 150
    assert ch1["cost_usd"] == 0.001


def test_cli_project_missing_path_exits_nonzero(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist"
    result = runner.invoke(app, ["--project", str(missing), "config"])
    assert result.exit_code != 0


def test_cli_project_and_json_config(tmp_path: Path, monkeypatch) -> None:
    proj_dir = tmp_path / "demo_book"
    proj_dir.mkdir()
    monkeypatch.setenv("PROJECT_NAME", "demo_book")
    monkeypatch.setenv("BASE_DIR", str(tmp_path))
    monkeypatch.setenv("PROJ_DIR", str(proj_dir))
    monkeypatch.setenv("NUM_CHAPTERS", "5")
    monkeypatch.setenv("WRITER_PROVIDER", "openrouter")
    monkeypatch.setenv("WRITER_MODEL", "test-writer")
    monkeypatch.setenv("REVIEWER_PRIMARY", "test-reviewer")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-123")
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["--project", str(tmp_path), "--json", "config"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["project_name"] == "demo_book"
    assert data["num_chapters"] == 5
    assert data["writer_model"] == "test-writer"


def test_cli_logs_json_with_costs(tmp_path: Path, monkeypatch) -> None:
    proj_dir = tmp_path / "demo_book"
    proj_dir.mkdir()
    monkeypatch.setenv("PROJECT_NAME", "demo_book")
    monkeypatch.setenv("BASE_DIR", str(tmp_path))
    monkeypatch.setenv("PROJ_DIR", str(proj_dir))
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-123")
    append_cost_entry(
        tmp_path,
        stage="canon_check",
        model="openrouter/free",
        prompt_tokens=42,
        completion_tokens=8,
        cost_usd=0.0,
        chapter=1,
    )
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["--project", str(tmp_path), "--json", "logs", "--costs"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["costs"]["entries"] == 1
    assert data["costs"]["total_tokens"] == 50


def test_cli_check_json_is_pure_json(tmp_path: Path, monkeypatch) -> None:
    """--json check must print ONLY the JSON result (machine-parseable stdout)."""
    proj_dir = tmp_path / "demo_book"
    proj_dir.mkdir()
    chapters = proj_dir / "chapters"
    chapters.mkdir()
    (chapters / "chapter_01.md").write_text("The rain kept time. " * 80, encoding="utf-8")
    (tmp_path / "CANON.md").write_text("- C01: TEST — fact\n", encoding="utf-8")
    monkeypatch.setenv("PROJECT_NAME", "demo_book")
    monkeypatch.setenv("BASE_DIR", str(tmp_path))
    monkeypatch.setenv("PROJ_DIR", str(proj_dir))
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-123")

    import scripts.canon_check as canon_check

    class FakeReviewer:
        model_name = "fake/reviewer"

        def check(self, prompt):
            return json.dumps({"pass": True, "violations": []}), self.model_name

    monkeypatch.setattr(canon_check, "select_reviewers", lambda w, s: [FakeReviewer()])
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, ["--project", str(tmp_path), "--json", "check", "1"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)  # fails if human lines pollute stdout
    assert data["pass"] is True
    assert data["reviewer"] == "fake/reviewer"
    assert data["text_sha256"]


def test_cli_verify_json_reports_checks(tmp_path: Path, monkeypatch) -> None:
    """--json verify must emit a JSON report with per-check results."""
    proj_dir = tmp_path / "demo_book"
    proj_dir.mkdir()
    (tmp_path / "CANON.md").write_text("- C01: TEST — fact\n", encoding="utf-8")
    monkeypatch.setenv("PROJECT_NAME", "demo_book")
    monkeypatch.setenv("BASE_DIR", str(tmp_path))
    monkeypatch.setenv("PROJ_DIR", str(proj_dir))
    monkeypatch.setenv("NUM_CHAPTERS", "1")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-123")
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(
        app, ["--project", str(tmp_path), "--json", "verify", "--check", "struct"]
    )
    assert result.exit_code == 1  # no chapters written yet -> struct fails
    data = json.loads(result.stdout)
    assert data["ok"] is False
    assert data["checks"]["struct"]["ok"] is False
    assert "MISSING" in data["checks"]["struct"]["output"]
