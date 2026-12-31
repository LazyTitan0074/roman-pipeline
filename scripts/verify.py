"""Generic verification checks for any roman-pipeline project.

No hardcoded user home paths, no book-specific manuscript markers. Checks:
  struct — chapters exist and are long enough, required story-bible files present
  build  — assembled manuscript contains every chapter's text
  epub   — EPUB contains every chapter's paragraphs
  review — canon registry covers every chapter with current (non-stale) verdicts
"""

from __future__ import annotations

import contextlib
import hashlib
import html
import io
import json
import re
import sys
import zipfile
from pathlib import Path
from typing import Any, Callable

MIN_CHAPTER_WORDS = 1000


def norm(t: str) -> str:
    """Normalize text for comparison."""
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    t = (
        t.replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2018", "'")
        .replace("\u2019", "'")
    )
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def _candidate_roots(settings) -> list[Path]:
    roots = [
        settings.base_dir,
        settings.proj_dir,
        settings.base_dir.parent,
        settings.proj_dir.parent,
    ]
    seen: set[Path] = set()
    out: list[Path] = []
    for root in roots:
        resolved = Path(root).resolve()
        if resolved not in seen:
            seen.add(resolved)
            out.append(resolved)
    return out


def _find_file(settings, name: str) -> Path | None:
    for root in _candidate_roots(settings):
        candidate = root / name
        if candidate.is_file():
            return candidate
    return None


def _chapter_path(settings, n: int) -> Path:
    return settings.proj_dir / "chapters" / f"chapter_{n:02d}.md"


def _paragraphs(text: str) -> list[str]:
    normalized = re.sub(r"#{1,6}\s*", "", norm(text))
    return [
        p.strip()
        for p in re.split(r"\n\s*\n", normalized)
        if len(p.strip()) > 120 and not re.match(r"^#{0,4}\s*\*{0,2}Scene \d+", p.strip())
    ]


def verify_struct(settings) -> bool:
    """Verify project structure: all chapters exist, have content, bible exists."""
    print("=== Structure Verification ===")
    ok = True

    for n in range(1, settings.num_chapters + 1):
        ch_file = _chapter_path(settings, n)
        if not ch_file.exists():
            print(f"  ❌ ch{n}: MISSING ({ch_file})")
            ok = False
            continue
        words = len(ch_file.read_text(encoding="utf-8").split())
        print(f"  ✅ ch{n}: {words} words")
        if words < MIN_CHAPTER_WORDS:
            print(f"    ⚠️  Very short (< {MIN_CHAPTER_WORDS} words)")
            ok = False

    for name in ("CANON.md", "VOICE.md", "BEAT_SHEET.md", "CHAPTER_CHECKLIST.md"):
        found = _find_file(settings, name)
        print(f"  {'✅' if found else '❌'} {name}" + (f" ({found})" if found else ""))
        if found is None:
            ok = False

    return ok


def verify_build(settings) -> bool:
    """Verify the assembled manuscript contains every chapter's text."""
    print("\n=== Build Verification ===")
    ok = True
    ms_file = _find_file(settings, "manuscript.md")
    if ms_file is None:
        print("  ❌ manuscript.md not found; run `roman-pipeline build`")
        return False
    official = _find_file(settings, "manuscript_official.md")
    if official is None:
        print("  ❌ manuscript_official.md not found; run `roman-pipeline build`")
        ok = False

    ms_norm = norm(ms_file.read_text(encoding="utf-8"))
    for n in range(1, settings.num_chapters + 1):
        ch_file = _chapter_path(settings, n)
        if not ch_file.exists():
            print(f"  ❌ ch{n}: missing source chapter ({ch_file})")
            ok = False
            continue
        missing = [
            p for p in _paragraphs(ch_file.read_text(encoding="utf-8")) if p[:80] not in ms_norm
        ]
        if missing:
            print(
                f"  ❌ ch{n}: {len(missing)} paragraphs missing from manuscript (ex: {missing[0][:80]})"
            )
            ok = False
        else:
            print(f"  ✅ ch{n}: all paragraphs present in manuscript")

    return ok


def _find_epub(settings) -> Path | None:
    candidates: list[Path] = []
    for root in _candidate_roots(settings):
        for p in (root / "publish").glob("*.epub"):
            candidates.append(p)
        candidates.extend(root.glob("*.epub"))
    if not candidates:
        return None
    wanted = re.sub(r"[^a-z0-9]+", "", settings.project_name.lower())
    for p in candidates:
        if wanted and wanted in re.sub(r"[^a-z0-9]+", "", p.stem.lower()):
            return p
    return candidates[0] if len(candidates) == 1 else None


def verify_epub(settings) -> bool:
    """Verify EPUB content matches the source chapters."""
    print("\n=== EPUB Verification ===")
    epub_path = _find_epub(settings)
    if epub_path is None:
        print("❌ EPUB not found in publish/ (or ambiguous: multiple .epub files)")
        return False

    ok = True
    with zipfile.ZipFile(epub_path) as z:
        ep = ""
        for i in range(1, settings.num_chapters + 1):
            entry = next(
                (
                    name
                    for name in (f"OEBPS/ch{i:02d}.xhtml", f"OEBPS/ch{i}.xhtml")
                    if name in z.namelist()
                ),
                None,
            )
            if entry is None:
                print(f"  ❌ ch{i}: missing in EPUB")
                ok = False
            else:
                ep += z.read(entry).decode("utf-8")

        epn = norm(ep)
        for n in range(1, settings.num_chapters + 1):
            ch_file = _chapter_path(settings, n)
            if not ch_file.exists():
                print(f"  ❌ ch{n}: missing source chapter")
                ok = False
                continue
            bad = [p for p in _paragraphs(ch_file.read_text(encoding="utf-8")) if p[:80] not in epn]
            if bad:
                print(f"  ❌ ch{n}: {len(bad)} paragraphs missing from EPUB (ex: {bad[0][:80]})")
                ok = False
            else:
                print(f"  ✅ ch{n}: all paragraphs found in EPUB")

    print(f"  EPUB size: {epub_path.stat().st_size} bytes")
    return ok


def verify_review(settings) -> bool:
    """Verify canon review logs and stale verdicts."""
    ok = True
    print("\n=== Review Verification ===")

    registry = _find_file(settings, "canon_registry.json")
    if registry is None:
        print("  ❌ canon_registry.json missing")
        return False

    reg = json.loads(registry.read_text(encoding="utf-8"))
    chapters = reg.get("chapters", {})
    for ch_str, data in sorted(
        chapters.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0
    ):
        status = data.get("status", "UNKNOWN")
        violations = data.get("violations", 0)
        reviewer = data.get("reviewer", "unknown")
        icon = "✅" if status == "pass" else "❌"
        print(f"  {icon} ch{ch_str}: {status} (violations: {violations}, reviewer: {reviewer})")
        if status != "pass":
            ok = False

        expected_sha = data.get("text_sha256")
        ch_file = _chapter_path(settings, int(ch_str)) if ch_str.isdigit() else None
        if expected_sha and ch_file is not None and ch_file.exists():
            actual_sha = hashlib.sha256(ch_file.read_bytes()).hexdigest()
            if actual_sha != expected_sha:
                print(f"    ❌ stale verdict: text_sha256 does not match {ch_file.name}")
                ok = False

    expected = {str(i) for i in range(1, settings.num_chapters + 1)}
    missing = expected - set(chapters.keys())
    if missing:
        print(f"  ❌ Missing reviews for chapters: {', '.join(sorted(missing))}")
        ok = False

    return ok


def run_verification(check: str, settings, json_output: bool = False) -> None:
    """Run selected verification checks; with json_output, print a JSON report."""
    checks: dict[str, Callable] = {
        "struct": verify_struct,
        "build": verify_build,
        "epub": verify_epub,
        "review": verify_review,
    }

    if check == "all":
        names = list(checks.keys())
    elif check in checks:
        names = [check]
    else:
        print(f"Unknown check: {check}. Options: {', '.join(checks.keys())}, all")
        sys.exit(1)

    all_ok = True
    results: dict[str, dict[str, Any]] = {}
    for name in names:
        fn = checks[name]
        buffer = io.StringIO()
        ok = True
        try:
            with contextlib.redirect_stdout(buffer):
                ok = bool(fn(settings))
        except Exception as e:
            ok = False
            buffer.write(f"  ❌ {fn.__name__} failed: {e}\n")
        results[name] = {"ok": ok, "output": buffer.getvalue().strip()}
        all_ok = all_ok and ok
        if not json_output:
            print(results[name]["output"])
            print()

    if json_output:
        print(json.dumps({"ok": all_ok, "checks": results}, ensure_ascii=False))
    else:
        print(f"{'=' * 40}")
        print(f"Result: {'ALL OK' if all_ok else 'PROBLEMS FOUND'}")
    if not all_ok:
        sys.exit(1)


if __name__ == "__main__":
    from .config import validate_env_or_die

    run_verification(sys.argv[1] if len(sys.argv) > 1 else "all", validate_env_or_die())
