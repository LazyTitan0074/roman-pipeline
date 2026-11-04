"""Runner cu retry capat (max 4/capitol), log per model, registru canon -> dq."""
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import os
BASE = Path(os.getenv("BASE_DIR", str(Path.cwd() / "workspace")))
PROJ = Path(os.getenv("PROJ_DIR", str(Path.cwd() / "projects" / "my_novel")))
MAX_ATTEMPTS = 4


def log_attempt(ch, attempt, writer, verdict, n_viol):
    with open(BASE / "retry_log.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"chapter": ch, "attempt": attempt, "writer": writer,
                            "verdict": verdict, "violations": n_viol,
                            "at": datetime.now(timezone.utc).isoformat()},
                           ensure_ascii=False) + "\n")


def sync_registry_dq(project_name="velvet_empire"):
    from libriscribe.knowledge_base import ProjectKnowledgeBase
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


def write_chapter(ch, project_name="my_novel"):
    """Write a chapter using libriscribe. Skips if chapter already exists locally."""
    import typer
    typer.confirm = lambda *a, **k: True
    import libriscribe.main as m
    m.typer.confirm = lambda *a, **k: True
    from libriscribe.agents.project_manager import ProjectManagerAgent
    pm = ProjectManagerAgent(llm_client=None)
    pm.load_project_data(project_name)
    pkb = pm.project_knowledge_base
    pm.initialize_llm_client(pkb.llm_provider, pkb.model)
    writer = pkb.llm_provider + "/" + str(pkb.model)
    
    # Check if chapter already exists - skip libriscribe for existing chapters
    ch_file = PROJ / (f"chapter_{ch:02d}.md")
    if ch_file.exists():
        # Try to verify the existing file is valid
        text = ch_file.read_text(encoding="utf-8")
        if len(text.strip()) > 50:
            print(f"chapter {ch}: using existing file ({len(text.split())} words)")
            return writer
    
    pm.write_and_review_chapter(ch)
    pm.checkpoint()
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
        f = PROJ / (f"chapter_{ch:02d}.md")
        # NOTE: Do not delete existing chapters - validate existing content
        writer = write_chapter(ch, settings.project_name)
        r = subprocess.run(
            [sys.executable, "-m", "scripts.canon_check", str(ch), writer],
            capture_output=True,
            text=True,
            cwd=str(BASE.parent),
            env={**os.environ, "PYTHONPATH": str(BASE.parent)},
        )
        out = r.stdout if r.stdout else r.stderr
        print(out[-1500:])
        v = json.loads((BASE / ("canon_verdict_ch" + str(ch) + ".json")).read_text(encoding="utf-8"))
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
        f = PROJ / (f"chapter_{ch:02d}.md")
        # NOTE: Do not delete existing chapters - validate existing content
        writer = write_chapter(ch, settings.project_name)
        r = subprocess.run(
            [sys.executable, "-m", "scripts.canon_check", str(ch), writer],
            capture_output=True,
            text=True,
            cwd=str(BASE.parent),
            env={**os.environ, "PYTHONPATH": str(BASE.parent)},
        )
        out = r.stdout if r.stdout else r.stderr
        print(out[-1500:])
        v = json.loads((BASE / ("canon_verdict_ch" + str(ch) + ".json")).read_text(encoding="utf-8"))
        log_attempt(ch, attempt, writer, "PASS" if v["pass"] else "FAIL", len(v["violations"]))
        if v["pass"]:
            print("ch%s PASS din incercarea %d" % (ch, attempt))
            return
        print("ch%s RESPINS (%d abateri), reincerc..." % (ch, len(v["violations"])))
    print("ch%s ESUAT dupa %d incercari — interventie umana necesara" % (ch, MAX_ATTEMPTS))
    raise SystemExit(1)


if __name__ == "__main__":
    main()
