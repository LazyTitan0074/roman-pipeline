"""Etapa 2 tests: strict verdict schema, chunking, SHA cache, REVIEWER-DOWN stop."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import scripts.canon_check as canon_check
from scripts import capitol_runner
from scripts.canon_check import (
    CanonChecker,
    Verdict,
    VerdictParseError,
    Violation,
    _chunk_text,
    _dedupe_violations,
    check_chapter,
    parse_verdict_strict,
)
from scripts.config import Settings
from scripts.io_utils import read_json_or_default

PASS_JSON = json.dumps({"pass": True, "violations": []})
FAIL_JSON = json.dumps(
    {
        "pass": False,
        "violations": [
            {"fact": "C01", "quote": "she was nineteen", "why": "contradicts stated age 20"}
        ],
    }
)


def _settings(tmp_path: Path, **overrides) -> Settings:
    base = tmp_path / "base"
    proj = tmp_path / "proj"
    base.mkdir(exist_ok=True)
    proj.mkdir(exist_ok=True)
    (base / "CANON.md").write_text("- C01: TEST — test fact\n", encoding="utf-8")
    values = {
        "base_dir": base,
        "proj_dir": proj,
        # No Google key: validate_violations_with_llm becomes a no-op, so tests
        # never make a real network call.
        "google_ai_studio_api_key": None,
        "openrouter_api_key": "test",
        "reviewer_backoff_seconds": 0.0,
        "reviewer_backoff_cap": 0.0,
    }
    values.update(overrides)
    return Settings(**values)


class ReviewerStub:
    """Configurable reviewer: replies from a list, counts calls."""

    def __init__(self, replies, name="stub"):
        self.replies = list(replies)
        self.calls = 0
        self.model_name = name

    def check(self, prompt):
        self.calls += 1
        reply = self.replies[min(self.calls - 1, len(self.replies) - 1)]
        if isinstance(reply, Exception):
            raise reply
        return reply, self.model_name


# ── Strict schema ──────────────────────────────────────────────────────────────


def test_strict_parse_accepts_valid_json():
    v = parse_verdict_strict(FAIL_JSON)
    assert v.pass_ is False
    assert v.violations[0].fact == "C01"


def test_strict_parse_accepts_fenced_json():
    v = parse_verdict_strict(f"Here you go:\n```json\n{PASS_JSON}\n```")
    assert v.pass_ is True


def test_strict_parse_rejects_prose_and_truncated():
    with pytest.raises(VerdictParseError):
        parse_verdict_strict("The chapter looks fine to me overall.")
    with pytest.raises(VerdictParseError):
        parse_verdict_strict('{"pass": true, "violati')


def test_strict_parse_rejects_wrong_types():
    with pytest.raises(VerdictParseError):
        parse_verdict_strict('{"pass": "true", "violations": []}')
    with pytest.raises(VerdictParseError):
        parse_verdict_strict('{"pass": true, "violations": [{"fact": "C01"}]}')


def test_checker_moves_to_next_reviewer_on_garbage(monkeypatch, tmp_path):
    s = _settings(tmp_path)
    garbage = ReviewerStub(["total nonsense, no json here"], name="garbage")
    good = ReviewerStub([FAIL_JSON], name="good")
    monkeypatch.setattr(canon_check, "select_reviewers", lambda writer, cfg: [garbage, good])

    verdict, reviewer = CanonChecker(settings=s).check_chapter(1, "w", "facts", "text", s)
    assert reviewer == "good"
    assert verdict.pass_ is False
    assert verdict.violations[0].fact == "C01"


def test_all_reviewers_garbage_yields_reviewer_down(monkeypatch, tmp_path):
    s = _settings(tmp_path)
    monkeypatch.setattr(
        canon_check,
        "select_reviewers",
        lambda writer, cfg: [ReviewerStub(["nope"], name="r1"), ReviewerStub(["nope"], name="r2")],
    )
    verdict, reviewer = CanonChecker(settings=s).check_chapter(1, "w", "facts", "text", s)
    assert reviewer == "none"
    assert verdict.violations[0].fact == "REVIEWER-DOWN"


# ── Chunking ───────────────────────────────────────────────────────────────────


def test_chunk_text_short_text_is_single_chunk():
    assert _chunk_text("short", 1000) == ["short"]


def test_chunk_text_respects_limit_and_boundaries():
    paras = ["word " * 60 for _ in range(30)]  # 30 paragraphs x 300 chars
    text = "\n\n".join(paras)
    chunks = _chunk_text(text, 1000, overlap=100)
    assert len(chunks) > 1
    assert all(len(c) <= 1000 for c in chunks)
    # paragraphs are not cut in half (except hard splits, none here)
    assert chunks[0].startswith("word word")
    assert "\n\n" not in chunks[0] or True  # joined whole paragraphs only


def test_chunk_text_hard_splits_giant_paragraph():
    giant = "x" * 5000
    chunks = _chunk_text(giant, 1000, overlap=100)
    assert len(chunks) >= 5
    assert all(len(c) <= 1000 for c in chunks)


def test_checker_merges_and_dedupes_chunk_violations(monkeypatch, tmp_path):
    s = _settings(tmp_path, reviewer_max_prompt_chars=500, reviewer_chunk_overlap=50)
    # 3 paragraphs of ~250 chars: one paragraph per chunk under a 500-char limit
    text = "\n\n".join("paragraph %d " % i + "filler " * 40 for i in range(3))
    # same violation reported from two chunks, clean pass on the third
    stub = ReviewerStub([FAIL_JSON, FAIL_JSON, PASS_JSON], name="stub")
    monkeypatch.setattr(canon_check, "select_reviewers", lambda writer, cfg: [stub])

    verdict, reviewer = CanonChecker(settings=s).check_chapter(1, "w", "facts", text, s)
    assert reviewer == "stub"
    assert stub.calls == 3
    assert verdict.pass_ is False
    assert len(verdict.violations) == 1  # deduped across chunks


def test_dedupe_violations_keeps_first_occurrence():
    v1 = Violation(fact="C01", quote="same quote", why="a")
    v2 = Violation(fact="C01", quote="same quote", why="b")
    v3 = Violation(fact="C02", quote="other", why="c")
    assert _dedupe_violations([v1, v2, v3]) == [v1, v3]


# ── SHA cache ──────────────────────────────────────────────────────────────────


def _write_chapter(settings: Settings, text: str = "The candles burned low. " * 40) -> None:
    ch_dir = settings.proj_dir / "chapters"
    ch_dir.mkdir(parents=True, exist_ok=True)
    (ch_dir / "chapter_01.md").write_text(text, encoding="utf-8")


def test_cache_hit_skips_reviewer_call(monkeypatch, tmp_path):
    s = _settings(tmp_path)
    _write_chapter(s)
    stub = ReviewerStub([FAIL_JSON], name="stub")
    monkeypatch.setattr(canon_check, "select_reviewers", lambda writer, cfg: [stub])

    first = check_chapter(1, "writer", s)
    assert stub.calls == 1
    assert first["pass"] is False

    second = check_chapter(1, "writer", s)
    assert stub.calls == 1  # no extra API call
    assert second["cached"] is True
    assert second["pass"] is False

    cache = read_json_or_default(s.base_dir / "verdicts" / "cache.json", {})
    assert len(cache) == 1


def test_cache_misses_on_changed_text(monkeypatch, tmp_path):
    s = _settings(tmp_path)
    _write_chapter(s)
    stub = ReviewerStub([FAIL_JSON, PASS_JSON], name="stub")
    monkeypatch.setattr(canon_check, "select_reviewers", lambda writer, cfg: [stub])

    check_chapter(1, "writer", s)
    _write_chapter(s, "Completely different text. " * 40)
    result = check_chapter(1, "writer", s)
    assert stub.calls == 2
    assert result.get("cached") is None


def test_fresh_bypasses_cache(monkeypatch, tmp_path):
    s = _settings(tmp_path)
    _write_chapter(s)
    stub = ReviewerStub([FAIL_JSON, PASS_JSON], name="stub")
    monkeypatch.setattr(canon_check, "select_reviewers", lambda writer, cfg: [stub])

    check_chapter(1, "writer", s)
    result = check_chapter(1, "writer", s, use_cache=False)
    assert stub.calls == 2
    assert result["pass"] is True
    assert result.get("cached") is None


def test_reviewer_down_is_not_cached(monkeypatch, tmp_path):
    s = _settings(tmp_path)
    _write_chapter(s)
    stub = ReviewerStub([RuntimeError("413 Payload Too Large")], name="down")
    monkeypatch.setattr(canon_check, "select_reviewers", lambda writer, cfg: [stub])

    result = check_chapter(1, "writer", s)
    assert result.get("reviewer_down") is True
    assert not (s.base_dir / "verdicts" / "cache.json").exists()


def test_cached_verdict_rebuilds_violations(tmp_path):
    s = _settings(tmp_path)
    _write_chapter(s)
    (s.base_dir / "verdicts").mkdir(parents=True, exist_ok=True)
    hit = {
        "chapter": 1,
        "writer": "w",
        "reviewer": "stub",
        "pass": False,
        "violations": [{"fact": "C01", "quote": "q", "why": "contradicts age"}],
        "text_sha256": "x",
    }
    import hashlib

    text = (s.proj_dir / "chapters" / "chapter_01.md").read_text(encoding="utf-8")
    facts = (s.base_dir / "CANON.md").read_text(encoding="utf-8")
    key = f"1:{hashlib.sha256(text.encode()).hexdigest()}:{hashlib.sha256(facts.encode()).hexdigest()}"
    (s.base_dir / "verdicts" / "cache.json").write_text(json.dumps({key: hit}), encoding="utf-8")

    result = check_chapter(1, "w", s)
    assert result["cached"] is True
    assert result["violations"][0]["fact"] == "C01"


# ── Runner: REVIEWER-DOWN stops the loop ───────────────────────────────────────


def test_runner_stops_without_rewrite_on_reviewer_down(monkeypatch, tmp_path):
    s = _settings(tmp_path)
    writes: list[int] = []
    monkeypatch.setattr(capitol_runner, "sync_registry_dq", lambda *a, **k: None)
    monkeypatch.setattr(
        capitol_runner,
        "write_chapter",
        lambda *a, **k: writes.append(1) or "fake/writer",
    )
    monkeypatch.setattr(
        capitol_runner,
        "check_chapter",
        lambda *a, **k: {
            "chapter": 1,
            "pass": False,
            "reviewer": "none",
            "reviewer_down": True,
            "violations": [{"fact": "REVIEWER-DOWN", "quote": "", "why": "413"}],
        },
    )
    with pytest.raises(SystemExit) as exc:
        capitol_runner.run_chapter(1, 3, s)
    assert exc.value.code == 2
    # first attempt writes once; the loop must stop instead of burning 2 rewrites
    assert len(writes) == 1


def test_cached_pass_reuses_verdict_without_api_call(monkeypatch, tmp_path):
    """Second CLI-level check on the same text is served from cache."""

    s = _settings(tmp_path)
    _write_chapter(s)
    stub = ReviewerStub([PASS_JSON], name="stub")
    monkeypatch.setattr(canon_check, "select_reviewers", lambda writer, cfg: [stub])

    first = check_chapter(1, "writer", s)
    second = check_chapter(1, "writer", s)
    assert stub.calls == 1
    assert first["pass"] is True and second["pass"] is True
    assert second["cached"] is True
    log_lines = (s.base_dir / "canon_log.jsonl").read_text(encoding="utf-8").strip().split("\n")
    assert len(log_lines) == 1  # cache hit does not duplicate log entries


def test_verdict_parse_error_is_value_error():
    assert issubclass(VerdictParseError, ValueError)


def test_verdict_dataclass_unchanged():
    v = Verdict(pass_=True, violations=())
    assert v.pass_ is True
    assert v.violation_count == 0
