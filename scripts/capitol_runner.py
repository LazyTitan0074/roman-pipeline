"""Runner cu retry capat (max 4/capitol), log per model, registru canon -> dq."""
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(os.getenv("BASE_DIR", str(Path.cwd() / "workspace")))
PROJ = Path(os.getenv("PROJ_DIR", str(Path.cwd() / "projects" / "my_novel")))
MAX_ATTEMPTS = 4


def log_attempt(ch, attempt, writer, verdict, n_viol):
    with open(BASE / "retry_log.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"chapter": ch, "attempt": attempt, "writer": writer,
                            "verdict": verdict, "violations": n_viol,
                            "at": datetime.now(timezone.utc).isoformat()},
                           ensure_ascii=False) + "\n")


def _libriscribe_import(module, name=None):
    """Import a LibriScribe symbol with a clear hint when the optional `writer` extra is missing."""
    import importlib

    try:
        mod = importlib.import_module(module)
    except ImportError as exc:
        raise RuntimeError(
            "LibriScribe is required for chapter generation. Install it with: pip install -e '.[writer]'"
        ) from exc
    return getattr(mod, name) if name else mod


def sync_registry_dq(project_name="velvet_empire"):
    ProjectKnowledgeBase = _libriscribe_import("libriscribe.knowledge_base", "ProjectKnowledgeBase")
    facts = {}
    for line in (BASE / "CANON.md").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("- C") and ":" in line:
            fid, ftxt = line[2:].split(":", 1)
            facts["CANON-" + fid.strip()] = "CANON (must respect): " + ftxt.strip()[:320]
    pkb = ProjectKnowledgeBase.load_from_file(str(PROJ / project_name / "project_data.json"))
    dq = dict(pkb.dynamic_questions or {})
    dq.update(facts)
    pkb.dynamic_questions = dq
    pkb.save_to_file(str(PROJ / project_name / "project_data.json"))
    print("dq synced: %d canon facts injected for next chapters" % len(facts))


def _canonical_chapter_path(ch):
    """Canonical location read by canon_check.py and struct_check_v.py."""
    return PROJ / "chapters" / f"chapter_{ch:02d}.md"


def _libriscribe_chapter_path(pm, ch):
    """Find the file LibriScribe just wrote (it uses unpadded names by default)."""
    candidates = [
        pm.project_dir / f"chapter_{ch}.md",
        pm.project_dir / f"chapter_{ch:02d}.md",
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


def write_chapter(ch, project_name="my_novel", force_rewrite=False):
    """Write a chapter and copy it to the canonical PROJ location.

    Existing chapters are reused only while they are being validated. After a
    rejected attempt the caller passes ``force_rewrite=True`` so the chapter is
    genuinely rewritten instead of being checked again unchanged.
    """
    import typer
    typer.confirm = lambda *a, **k: True
    m = _libriscribe_import("libriscribe.main")
    m.typer.confirm = lambda *a, **k: True
    ProjectManagerAgent = _libriscribe_import("libriscribe.agents.project_manager", "ProjectManagerAgent")
    pm = ProjectManagerAgent(llm_client=None)
    pm.load_project_data(project_name)
    pkb = pm.project_knowledge_base
    pm.initialize_llm_client(pkb.llm_provider, pkb.model)
    writer = pkb.llm_provider + "/" + str(pkb.model)

    target = _canonical_chapter_path(ch)
    if target.exists() and not force_rewrite:
        text = target.read_text(encoding="utf-8")
        if len(text.strip()) > 50:
            print(f"chapter {ch}: using existing file ({len(text.split())} words)")
            return writer

    if force_rewrite:
        print(f"chapter {ch}: rejected earlier - requesting a full rewrite")

    pm.write_and_review_chapter(ch)
    pm.checkpoint()

    written = _libriscribe_chapter_path(pm, ch)
    if written is None:
        raise FileNotFoundError(
            f"LibriScribe did not produce chapter {ch} in {pm.project_dir}"
        )

    if written.resolve() != target.resolve():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(written, target)
        print(f"chapter {ch}: copied {written} -> {target}")

    return writer


def main():
    import typer
    typer.confirm = lambda *a, **k: True
    from .config import get_settings
    settings = get_settings()
    ch = int(sys.argv[1])
    sync_registry_dq(settings.project_name)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        print("--- ch%s attempt %d/%d ---" % (ch, attempt, MAX_ATTEMPTS), flush=True)
        # NOTE: Do not delete existing chapters - validate existing content
        writer = write_chapter(ch, settings.project_name, force_rewrite=(attempt > 1))
        r = subprocess.run(
            [sys.executable, "-m", "scripts.canon_check", str(ch), writer],
            capture_output=True,
            text=True,
            cwd=str(BASE.parent),
            env={**os.environ, "PYTHONPATH": str(BASE.parent)},
        )
        out = r.stdout if r.stdout else r.stderr
        print(out[-1500:])
        v = json.loads((BASE / "verdicts" / ("canon_verdict_ch" + str(ch) + ".json")).read_text(encoding="utf-8"))
        log_attempt(ch, attempt, writer, "PASS" if v["pass"] else "FAIL", len(v["violations"]))
        if v["pass"]:
            print("ch%s PASS din incercarea %d" % (ch, attempt))
            return
        print("ch%s RESPINS (%d abateri), reincerc..." % (ch, len(v["violations"])))
    print("ch%s ESUAT dupa %d incercari — interventie umana necesara" % (ch, MAX_ATTEMPTS))


def run_chapter(ch: int, max_attempts: int, settings):
    """Wrapper for CLI compatibility."""
    import os
    os.environ["BASE_DIR"] = str(settings.base_dir)
    os.environ["PROJ_DIR"] = str(settings.proj_dir)
    
    global BASE, PROJ, MAX_ATTEMPTS
    BASE = settings.base_dir
    PROJ = settings.proj_dir
    MAX_ATTEMPTS = max_attempts
    
    # Re-implement main logic with passed parameters
    sync_registry_dq(settings.project_name)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        print("--- ch%s attempt %d/%d ---" % (ch, attempt, MAX_ATTEMPTS), flush=True)
        # NOTE: Do not delete existing chapters - validate existing content
        writer = write_chapter(ch, settings.project_name, force_rewrite=(attempt > 1))
        r = subprocess.run(
            [sys.executable, "-m", "scripts.canon_check", str(ch), writer],
            capture_output=True,
            text=True,
            cwd=str(BASE.parent),
            env={**os.environ, "PYTHONPATH": str(BASE.parent)},
        )
        out = r.stdout if r.stdout else r.stderr
        print(out[-1500:])
        v = json.loads((BASE / "verdicts" / ("canon_verdict_ch" + str(ch) + ".json")).read_text(encoding="utf-8"))
        log_attempt(ch, attempt, writer, "PASS" if v["pass"] else "FAIL", len(v["violations"]))
        if v["pass"]:
            print("ch%s PASS din incercarea %d" % (ch, attempt))
            return
        print("ch%s RESPINS (%d abateri), reincerc..." % (ch, len(v["violations"])))
    print("ch%s ESUAT dupa %d incercari — interventie umana necesara" % (ch, MAX_ATTEMPTS))
    raise SystemExit(1)


if __name__ == "__main__":
    main()
