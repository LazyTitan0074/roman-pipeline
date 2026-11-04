"""Regression tests for scripts/struct_check_v.py.

Covers the fixes from the 2026-11-04 audit:
- per-chapter cast instead of forcing Elena into every chapter
- correct PASS/FAIL label when a cast member is missing
- ``\\Z`` in load_outline_endings (last chapter must not be dropped)
- struct_verdict_chN.json is written
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

import scripts.struct_check_v as sc


def _write_outline(proj: Path, chapters: list[tuple[int, str]]) -> None:
    lines: list[str] = []
    for number, ending in chapters:
        lines += [
            f"## Chapter {number}: Test",
            "### Key Events",
            "- Start.",
            f"- {ending}",
            "",
        ]
    (proj / "outline.md").write_text("\n".join(lines), encoding="utf-8")


def _chapter_text(include_catherine: bool = True) -> str:
    sentence = "Annie walked through the quiet street and counted the lights. "
    body = "\n\n".join(
        f"### Scene {i} — Test\n\n{sentence * 25}"
        for i in range(1, 5)
    )
    if include_catherine:
        body += "\n\nCatherine watched her from the door."
    return (
        "# Chapter\n\n"
        f"{body}\n\n"
        "Annie was hooked on the authority.\n\n"
        "*End of Chapter*\n"
    )


def test_expected_cast_is_per_chapter() -> None:
    assert "elena" not in sc.EXPECTED_CAST[2]
    assert "elena" in sc.EXPECTED_CAST[3]
    all_names = {name for cast in sc.EXPECTED_CAST.values() for name in cast}
    assert "richard" not in all_names


def test_load_outline_endings_includes_last_chapter(tmp_path: Path) -> None:
    _write_outline(
        tmp_path,
        [(1, "Annie is hooked on the authority."), (10, "The Velvet Empire is secure.")],
    )
    endings = sc.load_outline_endings(tmp_path / "outline.md")
    assert endings[1] == "Annie is hooked on the authority."
    assert endings[10] == "The Velvet Empire is secure."


def test_main_passes_and_writes_verdict(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "chapters").mkdir()
    (proj / "verdicts").mkdir()
    _write_outline(proj, [(1, "Annie is hooked on the authority.")])
    (proj / "chapters" / "chapter_01.md").write_text(_chapter_text(), encoding="utf-8")

    monkeypatch.setattr(sys, "argv", ["struct_check_v.py", "1", "--proj", str(proj)])
    with pytest.raises(SystemExit) as exc:
        sc.main()

    assert exc.value.code == 0
    verdict = json.loads((proj / "verdicts" / "struct_verdict_ch01.json").read_text(encoding="utf-8"))
    assert verdict["pass"] is True
    assert verdict["cast"]["missing"] == []
    assert verdict["ending"]["expected"] == "Annie is hooked on the authority."


def test_missing_cast_fails_with_correct_label(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "chapters").mkdir()
    (proj / "verdicts").mkdir()
    _write_outline(proj, [(1, "Annie is hooked on the authority.")])
    (proj / "chapters" / "chapter_01.md").write_text(
        _chapter_text(include_catherine=False), encoding="utf-8"
    )

    monkeypatch.setattr(sys, "argv", ["struct_check_v.py", "1", "--proj", str(proj)])
    with pytest.raises(SystemExit) as exc:
        sc.main()

    out = capsys.readouterr().out
    assert exc.value.code == 1
    assert "[FAIL] cast: missing=['catherine']" in out
    assert "[PASS] cast: missing" not in out

    verdict = json.loads((proj / "verdicts" / "struct_verdict_ch01.json").read_text(encoding="utf-8"))
    assert verdict["pass"] is False
    assert verdict["cast"]["missing"] == ["catherine"]
