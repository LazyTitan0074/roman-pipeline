"""Chapter runner: retry loop, per-attempt log, canon check on the same path as the CLI."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

from .canon_check import check_chapter
from .config import Settings, get_settings, validate_env_or_die
from .io_utils import append_jsonl, atomic_write_text


def _libriscribe_import(module: str, name: str | None = None):
    """Import a LibriScribe symbol with a clear hint when the optional `writer` extra is missing."""
    import importlib

    try:
        mod = importlib.import_module(module)
    except ImportError as exc:
        raise RuntimeError(
            "LibriScribe is required for chapter generation. Install it with: pip install -e '.[writer]'"
        ) from exc
    return getattr(mod, name) if name else mod


def log_attempt(base: Path, ch: int, attempt: int, writer: str, verdict: str, n_viol: int) -> None:
    append_jsonl(
        Path(base) / "retry_log.jsonl",
        {
            "chapter": ch,
            "attempt": attempt,
            "writer": writer,
            "verdict": verdict,
            "violations": n_viol,
            "at": datetime.now(timezone.utc).isoformat(),
        },
    )


def sync_registry_dq(project_name: str, settings: Settings | None = None) -> None:
    cfg = settings or get_settings()
    ProjectKnowledgeBase = _libriscribe_import("libriscribe.knowledge_base", "ProjectKnowledgeBase")
    facts = {}
    for line in (cfg.base_dir / "CANON.md").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("- C") and ":" in line:
            fid, ftxt = line[2:].split(":", 1)
            facts["CANON-" + fid.strip()] = "CANON (must respect): " + ftxt.strip()[:320]
    data_path = cfg.proj_dir / project_name / "project_data.json"
    if not data_path.exists():
        data_path = cfg.proj_dir / "project_data.json"
    pkb = ProjectKnowledgeBase.load_from_file(str(data_path))
    dq = dict(pkb.dynamic_questions or {})
    dq.update(facts)
    pkb.dynamic_questions = dq
    pkb.save_to_file(str(data_path))
    print("dq synced: %d canon facts injected for next chapters" % len(facts))


def _canonical_chapter_path(ch: int, settings: Settings) -> Path:
    """Canonical location read by canon_check and struct_check_v."""
    return settings.proj_dir / "chapters" / f"chapter_{ch:02d}.md"


def _libriscribe_chapter_path(pm, ch: int) -> Path | None:
    """Find the file LibriScribe just wrote (it uses unpadded names by default)."""
    for path in (
        Path(pm.project_dir) / f"chapter_{ch}.md",
        Path(pm.project_dir) / f"chapter_{ch:02d}.md",
    ):
        if path.exists():
            return path
    return None


def write_chapter(
    ch: int,
    project_name: str = "my_novel",
    force_rewrite: bool = False,
    settings: Settings | None = None,
) -> str:
    """Write a chapter and copy it to the canonical location.

    Existing chapters are reused only while they are being validated. After a
    rejected attempt the caller passes ``force_rewrite=True`` so the chapter is
    genuinely rewritten instead of being checked again unchanged.
    """
    from unittest.mock import patch

    cfg = settings or get_settings()
    _libriscribe_import("libriscribe.main")
    ProjectManagerAgent = _libriscribe_import(
        "libriscribe.agents.project_manager", "ProjectManagerAgent"
    )
    pm = ProjectManagerAgent(llm_client=None)
    pm.load_project_data(project_name)
    pkb = pm.project_knowledge_base
    pm.initialize_llm_client(pkb.llm_provider, pkb.model)
    writer = pkb.llm_provider + "/" + str(pkb.model)

    target = _canonical_chapter_path(ch, cfg)
    if target.exists() and not force_rewrite:
        text = target.read_text(encoding="utf-8")
        if len(text.strip()) > 50:
            print(f"chapter {ch}: using existing file ({len(text.split())} words)")
            return writer

    if force_rewrite:
        print(f"chapter {ch}: rejected earlier - requesting a full rewrite")

    with patch("typer.confirm", return_value=True):
        pm.write_and_review_chapter(ch)
    pm.checkpoint()

    written = _libriscribe_chapter_path(pm, ch)
    if written is None:
        raise FileNotFoundError(f"LibriScribe did not produce chapter {ch} in {pm.project_dir}")

    if written.resolve() != target.resolve():
        atomic_write_text(target, written.read_text(encoding="utf-8"))
        print(f"chapter {ch}: copied {written} -> {target}")

    return writer


def run_chapter(ch: int, max_attempts: int, settings: Settings) -> None:
    """Run the full write -> canon check -> retry loop for one chapter.

    A REVIEWER-DOWN result is an infrastructure failure, not a chapter
    rejection: the loop stops immediately (no rewrite burns writer tokens on a
    chapter that was never actually reviewed) and exits with code 2.
    """
    sync_registry_dq(settings.project_name, settings)
    for attempt in range(1, max_attempts + 1):
        print("--- ch%s attempt %d/%d ---" % (ch, attempt, max_attempts), flush=True)
        writer = write_chapter(
            ch, settings.project_name, force_rewrite=(attempt > 1), settings=settings
        )
        result = check_chapter(ch, writer, settings)
        if result.get("reviewer_down"):
            print(
                "ch%s REVIEWER-DOWN — capitolul NU a fost respins; repară accesul "
                "la revieweri și re-rulează check, fără rescriere" % ch
            )
            raise SystemExit(2)
        log_attempt(
            settings.base_dir,
            ch,
            attempt,
            writer,
            "PASS" if result["pass"] else "FAIL",
            len(result["violations"]),
        )
        if result["pass"]:
            print("ch%s PASS din incercarea %d" % (ch, attempt))
            return
        print("ch%s RESPINS (%d abateri), reincerc..." % (ch, len(result["violations"])))
    print("ch%s ESUAT dupa %d incercari — interventie umana necesara" % (ch, max_attempts))
    raise SystemExit(1)


def main() -> None:
    settings = validate_env_or_die()
    if len(sys.argv) < 2:
        print("usage: python -m scripts.capitol_runner <chapter>")
        raise SystemExit(2)
    ch = int(sys.argv[1])
    run_chapter(ch, settings.max_attempts, settings)


if __name__ == "__main__":
    main()
