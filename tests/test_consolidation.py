"""Regression tests for Etapa 1 consolidation: injection, backoff, verdict preservation."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from scripts.canon_check import (
    CanonChecker,
    Verdict,
    Violation,
    log_verdict,
    retry_with_backoff,
    select_reviewers,
)
from scripts.config import Settings
from scripts.sync_all import sync_all

REPO_ROOT = Path(__file__).resolve().parent.parent


def _settings(tmp_path: Path, **overrides) -> Settings:
    base = tmp_path / "base"
    proj = tmp_path / "proj"
    base.mkdir(exist_ok=True)
    proj.mkdir(exist_ok=True)
    values = {
        "base_dir": base,
        "proj_dir": proj,
        "google_ai_studio_api_key": "test",
        "groq_api_key": "test",
        "mistral_api_key": "test",
        "openrouter_api_key": "test",
    }
    values.update(overrides)
    return Settings(**values)


def test_reviewer_selection_is_configurable_and_never_writer(monkeypatch, tmp_path):
    import scripts.canon_check as cc

    class Dummy:
        def __init__(self, model_name="dummy", settings=None):
            self.model_name = model_name

    monkeypatch.setattr(cc, "FlashLiteReviewer", Dummy)
    monkeypatch.setattr(cc, "GroqReviewer", Dummy)
    monkeypatch.setattr(cc, "MistralReviewer", Dummy)
    monkeypatch.setattr(cc, "OllamaReviewer", Dummy)

    s = _settings(
        tmp_path,
        reviewer_primary="groq/gpt-oss-120b",
        reviewer_fallback_chain=["mistral/ministral-8b-latest"],
    )
    names = [r.model_name for r in select_reviewers("groq/gpt-oss-120b", s)]
    assert names == ["mistral/ministral-8b-latest"]


def test_backoff_doubles_and_caps():
    sleeps: list[float] = []
    calls = 0

    def flaky():
        nonlocal calls
        calls += 1
        if calls < 3:
            raise RuntimeError("429")
        return "ok"

    out = retry_with_backoff(flaky, retries=3, base_delay=0.5, cap=1.0, sleep=sleeps.append)
    assert out == "ok"
    assert sleeps == [0.5, 1.0]
    assert calls == 3


def test_checker_falls_back_after_transient_errors(monkeypatch, tmp_path):
    s = _settings(tmp_path, reviewer_backoff_seconds=0.0, reviewer_backoff_cap=0.0)

    class Broken:
        model_name = "broken"

        def check(self, prompt):
            raise RuntimeError("413 Payload Too Large")

    class Working:
        model_name = "working"

        def check(self, prompt):
            return '{"pass": true, "violations": []}', self.model_name

    monkeypatch.setattr(
        "scripts.canon_check.select_reviewers", lambda writer, cfg: [Broken(), Working()]
    )
    verdict, reviewer = CanonChecker(settings=s).check_chapter(1, "fake/writer", "C01", "text", s)
    assert verdict.pass_ is True
    assert reviewer == "working"


def test_reviewer_down_is_marked_and_does_not_overwrite_manual_pass(tmp_path):
    s = _settings(tmp_path)
    log_verdict(
        s.base_dir,
        1,
        "writer",
        "reviewer",
        Verdict(pass_=True, violations=()),
        text_sha256="abc",
    )
    reg_path = s.base_dir / "canon_registry.json"
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    reg["chapters"]["1"]["manual_verified"] = True
    reg["chapters"]["1"]["manual_evidence"] = "human spot-check"
    reg_path.write_text(json.dumps(reg), encoding="utf-8")

    result = log_verdict(
        s.base_dir,
        1,
        "writer",
        "none",
        Verdict(pass_=False, violations=(Violation("REVIEWER-DOWN", "", "down"),)),
        text_sha256="abc",
    )
    assert result["reviewer_down"] is True
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    assert reg["chapters"]["1"]["status"] == "pass"
    assert reg["chapters"]["1"]["manual_verified"] is True
    assert reg["chapters"]["1"]["manual_evidence"] == "human spot-check"


def test_sync_all_uses_settings_paths_only(tmp_path):
    s = _settings(tmp_path)
    (s.base_dir / "characters.json").write_text(
        json.dumps({"characters": [{"name": "Leah", "age": "20"}]}), encoding="utf-8"
    )
    target = sync_all(s)
    data = json.loads(target.read_text(encoding="utf-8"))
    assert "Leah" in data["characters"]


def test_import_has_no_env_side_effects():
    env = {k: v for k, v in os.environ.items() if not k.startswith("ROMAN_PIPELINE_")}
    env["ROMAN_PIPELINE_TEST_MODE"] = "1"
    code = (
        "import sys; sys.path.insert(0, %r); "
        "import scripts.cli, scripts.canon_check, scripts.capitol_runner, "
        "scripts.sync_all, scripts.verify; "
        "assert not hasattr(scripts.capitol_runner, 'BASE'); "
        "assert not hasattr(scripts.canon_check, 'BASE'); "
        "print('clean')" % str(REPO_ROOT)
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=tempfile.gettempdir(),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "clean" in proc.stdout
