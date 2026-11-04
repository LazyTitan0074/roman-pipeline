"""Canon check pe lista de fapte (NU pe "citeste biblia").

Reviewer = model DIFERIT de writer. Primar: gemini-2.5-flash-lite.
Fallback: ollama, apoi groq, apoi ministral (sarind modelul care a scris).
Orice abatere => respins, fara netezire.

Uz: python -m scripts.canon_check <nr_cap> [writer_model]

Note: fiecare verdict contine SHA-256 al textului verificat, ca sa se poata
detecta un verdict "stale" dupa ce capitolul a fost modificat.
"""
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv


def _find_project_env():
    """Find the project .env from cwd, parents, or immediate subdirectories."""
    explicit = os.getenv("ROMAN_PIPELINE_ENV_FILE")
    if explicit:
        p = Path(explicit).expanduser()
        if p.exists():
            return p
    for p in [Path.cwd()] + list(Path.cwd().parents):
        f = p / ".env"
        if f.exists():
            return f
    try:
        for sub in Path.cwd().iterdir():
            if sub.is_dir() and not sub.name.startswith("."):
                f = sub / ".env"
                if f.exists():
                    try:
                        if "PROJECT_NAME" in f.read_text(encoding="utf-8"):
                            return f
                    except Exception:
                        pass
    except OSError:
        pass
    return None


load_dotenv()  # Load .env from cwd before computing BASE/PROJ
_env_file = _find_project_env()
if _env_file is not None:
    load_dotenv(_env_file)  # Project-specific .env overrides

BASE = Path(os.getenv("BASE_DIR", str(Path.cwd() / "workspace")))
PROJ = Path(os.getenv("PROJ_DIR", str(Path.cwd() / "projects" / "my_novel")))

PROMPT = """You are a canon continuity checker for the novel "The Velvet Empire".
AUTHORITATIVE STORY FACTS (any contradiction = fail):
{facts}

CHAPTER {ch} TEXT:
{text}

Compare EVERY factual claim about named people, ages, relationships, parentage, past events,
world rules, numbers, and timeline (who appears when).
Return ONLY this JSON, nothing else:
{{"pass": true/false, "violations": [{{"fact": "C##", "quote": "<exact chapter quote>", "why": "<what it contradicts>"}}]}}

Rules: a single contradiction in a declared fact => pass=false. Prose quality is NOT your job. Do not smooth over contradictions. Empty violations + pass=true only if fully clean.

TIMING AND CHARACTER GATES (binding for this book):
- C05 COLE: Cole may be named or appear ONLY from chapter 9 onward. Any mention of Cole in chapters 1-8 IS a violation. Vague references to "her past" without the name are NOT a violation.
- C04/C15 RICHARD: Richard is a non-entity. He must never be staged as physically present, speaking, or reacting. A mention of his name in backstory or dialogue is NOT itself a violation; putting him in a scene IS.
- C13/C10 OWNERSHIP: Annie may say "I am yours" (or an equivalent ownership claim) ONLY from chapter 8 onward, after Catherine's correction. Before chapter 8, such a claim by Annie IS a violation. Catherine saying "You are mine" is allowed in ch2 and ch4.
- C12 VOICE: Catherine NEVER raises her voice. A shouted or yelled line by Catherine IS a violation.
- C11 POWER: Catherine does not use guns or goons to solve problems. A car used as transport is NOT a violation. Thugs carrying weapons is NOT a violation. Catherine directing armed security to control someone IS a violation.
- C14: Neither Catherine nor Annie says "I love you". Any such line IS a violation.
- C08 REVEAL: Annie learning that Catherine is Elena's stepmother is correct once revealed; later references are NOT violations.
- C09: Annie's safeword "Red" exists and is honoured. She rarely uses it because structure is her safety.

ANTI-FALSE-POSITIVE RULES (binding, take precedence):
- Only DECLARED facts count: names, ages, filiation, events, numbers, chronological appearances.
- Behaviour, tone, or implied mood is NEVER a violation unless a gate above names it explicitly.
- A quote that CONFIRMS a fact is NEVER a violation of that fact.
- Do NOT invent rules. Do NOT flag a fact that is merely not mentioned. Absence is not a contradiction.
- Do NOT flag the same line more than once.
- ARITHMETIC: you are checking CHAPTER {ch}. Anything allowed "from chapter N onward" is CORRECT when {ch} >= N.
- Keep every "why" under 20 words. Keep the whole reply under 1200 tokens."""


def check_flash_lite(prompt):
    from google import genai
    c = genai.Client(api_key=os.getenv("GOOGLE_AI_STUDIO_API_KEY"))
    r = c.models.generate_content(model="gemini-2.5-flash-lite", contents=prompt)
    return (r.text or "").strip(), "gemini-2.5-flash-lite"


def check_groq(prompt):
    import requests
    api_key = os.getenv("GROQ_API_KEY") or os.getenv("BEDROCK_MANTLE_API_KEY")
    r = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {api_key}"},
        json={"model": "openai/gpt-oss-120b",
              "messages": [{"role": "user", "content": prompt}],
              "max_tokens": 2500, "temperature": 0.1},
        timeout=120)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip(), "groq/gpt-oss-120b"


def check_ollama(prompt):
    import requests
    r = requests.post(
        "http://localhost:11434/v1/chat/completions",
        headers={"Content-Type": "application/json"},
        json={"model": "qwen2.5:7b",
              "messages": [{"role": "user", "content": prompt}],
              "options": {"num_predict": 2500},
              "temperature": 0.1},
        timeout=300)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip(), "ollama/qwen2.5:7b"


def check_ministral(prompt):
    import requests
    r = requests.post(
        "https://api.mistral.ai/v1/chat/completions",
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {os.getenv('MISTRAL_API_KEY')}"},
        json={"model": "ministral-8b-latest",
              "messages": [{"role": "user", "content": prompt}],
              "max_tokens": 2500, "temperature": 0.1},
        timeout=120)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip(), "mistral/ministral-8b-latest"


# Ordered as configured in REVIEWER_FALLBACK_CHAIN: gemini -> ollama -> groq -> ministral.
REVIEWERS = (
    ("gemini-2.5-flash-lite", check_flash_lite),
    ("qwen2.5:7b", check_ollama),
    ("gpt-oss-120b", check_groq),
    ("ministral-8b-latest", check_ministral),
)


def reviewer_order(writer=""):
    """Reviewer chain with the writer's own model removed (reviewer != writer)."""
    w = (writer or "").lower()
    order = []
    for marker, fn in REVIEWERS:
        if marker in w:
            continue
        order.append(fn)
    return order


def is_hedge(why):
    """True only for explicit non-findings, never for a real violation."""
    return bool(re.search(
        r'\b(no violation|not a violation|does not violate|contains? no violation|'
        r'does not contain (a )?violation|no issue|is correct|'
        r'no contradiction|allowed|permitted|as required|as expected)\b',
        why, re.I))


def parse_verdict(raw):
    try:
        return json.loads(raw)
    except Exception:
        pass
    s = raw.strip()
    if s.startswith("```"):
        s = s.split("\n", 1)[1] if "\n" in s else s[3:]
        if s.rstrip().endswith("```"):
            s = s.rstrip()[: -3]
    try:
        return json.loads(s)
    except Exception:
        pass
    s2, e = s.find("{"), s.rfind("}")
    if s2 >= 0 and e > s2:
        try:
            return json.loads(s[s2:e + 1])
        except Exception:
            pass
    # Truncation-proof fallback: harvest complete violation objects.
    out = []
    for m in re.finditer(
        r'\{\s*"fact"\s*:\s*"([^"]+)"\s*,\s*"quote"\s*:\s*"((?:[^"\\]|\\.)*)"'
        r'\s*,\s*"why"\s*:\s*"((?:[^"\\]|\\.)*)"\s*\}', s):
        why = m.group(3)
        if is_hedge(why):
            continue
        out.append({"fact": m.group(1), "quote": m.group(2)[:200], "why": why[:200]})
    if out:
        return {"pass": False, "violations": out[:10]}
    if re.search(r'"pass"\s*:\s*true', s):
        return {"pass": True, "violations": []}
    return {"pass": False, "violations": [{"fact": "PARSE", "quote": raw[:200], "why": "unparseable verdict"}]}


def _chapter_path(ch):
    return PROJ / "chapters" / f"chapter_{ch:02d}.md"


def _run_review(prompt, writer):
    err = None
    for fn in reviewer_order(writer):
        try:
            return (*fn(prompt), None)
        except Exception as e:
            err = f"{fn.__name__}: {str(e)[:150]}"
    return None, "none", err or "all reviewers failed"


def _dedupe(violations):
    seen = set()
    out = []
    for v in violations:
        key = (str(v.get("fact", "")), str(v.get("quote", ""))[:160])
        if key in seen:
            continue
        seen.add(key)
        out.append(v)
    return out


def check_chapter(n, writer, settings=None):
    """Run canon check on an existing chapter file. Used by CLI."""
    ch = int(n)
    ch_file = _chapter_path(ch)
    if not ch_file.exists():
        print(f"ERROR: missing chapter file: {ch_file}")
        print("Refusing to write a verdict for a chapter that does not exist.")
        return {"chapter": ch, "pass": False, "violations": [
            {"fact": "MISSING", "quote": "", "why": f"no manuscript at {ch_file}"}]}

    facts = (BASE / "CANON.md").read_text(encoding="utf-8")
    text = ch_file.read_text(encoding="utf-8")
    prompt = PROMPT.format(facts=facts, ch=ch, text=text)

    raw, reviewer, err = _run_review(prompt, writer)
    if raw is None:
        verdict = {"pass": False, "violations": [
            {"fact": "REVIEWER-DOWN", "quote": "", "why": err}]}
    else:
        verdict = parse_verdict(raw)
        kept = [v for v in verdict.get("violations", [])
                if not is_hedge(str(v.get("why", "")))]
        kept = _dedupe(kept)
        verdict = {"pass": len(kept) == 0, "violations": kept}

    result = {
        "chapter": ch,
        "writer": writer,
        "reviewer": reviewer,
        "pass": bool(verdict.get("pass")),
        "violations": verdict.get("violations", []),
        "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "text_words": len(text.split()),
        "at": datetime.now(timezone.utc).isoformat(),
    }

    (BASE / "verdicts" / f"canon_verdict_ch{ch}.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(BASE / "canon_log.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(result, ensure_ascii=False) + "\n")

    # registry update (keeps any _meta block intact)
    regp = BASE / "canon_registry.json"
    if regp.exists():
        reg = json.loads(regp.read_text(encoding="utf-8"))
        reg.setdefault("chapters", {})[str(ch)] = {
            "status": "pass" if result["pass"] else "FAIL",
            "reviewer": reviewer,
            "violations": len(result["violations"]),
            "text_sha256": result["text_sha256"],
            "at": result["at"],
        }
        regp.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"chapter={ch} writer={writer} reviewer={reviewer} "
          f"verdict={'PASS' if result['pass'] else 'FAIL'} "
          f"violations={len(result['violations'])} sha256={result['text_sha256'][:12]}")
    for v in result["violations"][:10]:
        print(f" - [{v.get('fact')}] {str(v.get('why'))[:160]}")
    return result


def main():
    if len(sys.argv) < 2:
        print("usage: python -m scripts.canon_check <chapter> [writer_model]")
        raise SystemExit(2)
    ch = int(sys.argv[1])
    writer = sys.argv[2] if len(sys.argv) > 2 else "unknown"
    result = check_chapter(ch, writer)
    raise SystemExit(0 if result.get("pass") else 1)


if __name__ == "__main__":
    main()
