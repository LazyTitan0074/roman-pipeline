"""Single canon-check implementation: typed verdicts, configured reviewer chain, verdict I/O.

The reviewer is always a different model from the writer. Primary reviewer and
fallback chain come from Settings (REVIEWER_PRIMARY / REVIEWER_FALLBACK_CHAIN),
with bounded exponential backoff on transient failures. Every verdict carries
the SHA-256 of the exact text that was reviewed so stale verdicts are detectable.

Usage: python -m scripts.canon_check <chapter> [writer_model]
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, List, Protocol

from .config import Settings, get_settings, validate_env_or_die
from .io_utils import append_jsonl, atomic_write_json, read_json_or_default

PROMPT = """You are a canon continuity checker for the novel (see CANON.md).
AUTHORITATIVE STORY FACTS (any contradiction = fail):
{facts}

CHAPTER {ch} TEXT:
{text}

Compare EVERY factual claim about named people, ages, relationships, parentage, past events,
world rules, numbers, and timeline (who appears when).
Return ONLY this JSON, nothing else:
{{"pass": true/false, "violations": [{{"fact": "C##", "quote": "<exact chapter quote>", "why": "<what it contradicts>"}}]}}

Rules: a single contradiction in a declared fact => pass=false. Prose quality is NOT your job. Do not smooth over contradictions. Empty violations + pass=true only if fully clean.

TIMING AND CHARACTER GATES (binding for this book): see AUTHORITATIVE STORY FACTS above. Apply any chapter-specific gates declared there.

ANTI-FALSE-POSITIVE RULES (binding, take precedence):
- Only DECLARED facts count: names, ages, filiation, events, numbers, chronological appearances.
- Behaviour, tone, or implied mood is NEVER a violation unless a gate above names it explicitly.
- A quote that CONFIRMS a fact is NEVER a violation of that fact.
- Do NOT invent rules. Do NOT flag a fact that is merely not mentioned. Absence is not a contradiction.
- Do NOT flag the same line more than once.
- ARITHMETIC: you are checking CHAPTER {ch}. Anything allowed "from chapter N onward" is CORRECT when {ch} >= N.
- Keep every "why" under 20 words. Keep the whole reply under 1200 tokens."""


@dataclass(frozen=True)
class Violation:
    fact: str
    quote: str
    why: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Verdict:
    pass_: bool
    violations: tuple[Violation, ...]

    def to_dict(self) -> dict:
        return {"pass": self.pass_, "violations": [v.to_dict() for v in self.violations]}

    @property
    def violation_count(self) -> int:
        return len(self.violations)


@dataclass(frozen=True)
class CanonFact:
    id: str
    label: str
    description: str
    raw_line: str


class Reviewer(Protocol):
    """Protocol for any model that can review a chapter."""

    model_name: str

    def check(self, prompt: str) -> tuple[str, str]: ...


class BaseReviewer:
    """Shared logic for all reviewers."""

    def __init__(self, model_name: str, settings: Settings | None = None):
        self.model_name = model_name
        self.settings = settings or get_settings()

    def check(self, prompt: str) -> tuple[str, str]:
        text = self._call(prompt)
        try:
            from .logs import append_cost_entry

            append_cost_entry(
                self.settings.base_dir,
                stage="canon_check",
                model=self.model_name,
                prompt_tokens=max(1, len(prompt) // 4),
                completion_tokens=max(1, len(text) // 4) if text else 0,
                cost_usd=0.0,
            )
        except Exception:
            pass
        return text, self.model_name

    def _call(self, prompt: str) -> str:
        raise NotImplementedError


class FlashLiteReviewer(BaseReviewer):
    def __init__(self, model_name: str = "gemini-2.5-flash-lite", settings: Settings | None = None):
        super().__init__(model_name, settings)
        from google import genai

        self._client = genai.Client(api_key=self.settings.google_ai_studio_api_key)

    def _call(self, prompt: str) -> str:
        r = self._client.models.generate_content(model=self.model_name, contents=prompt)
        return (r.text or "").strip()


class GroqReviewer(BaseReviewer):
    def __init__(self, model_name: str = "groq/gpt-oss-120b", settings: Settings | None = None):
        super().__init__(model_name, settings)
        import requests

        self._session = requests.Session()
        self._session.headers.update(
            {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.settings.groq_api_key}",
            }
        )
        self._url = "https://api.groq.com/openai/v1/chat/completions"
        self._api_model = model_name.split("/", 1)[1] if "/" in model_name else model_name

    def _call(self, prompt: str) -> str:
        r = self._session.post(
            self._url,
            json={
                "model": self._api_model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 2500,
                "temperature": 0.1,
            },
            timeout=120,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip()


class OllamaReviewer(BaseReviewer):
    def __init__(self, model_name: str = "ollama/qwen2.5:7b", settings: Settings | None = None):
        super().__init__(model_name, settings)
        import requests

        self._session = requests.Session()
        self._session.headers.update({"Content-Type": "application/json"})
        self._url = "http://localhost:11434/v1/chat/completions"
        self._api_model = model_name.split("/", 1)[1] if "/" in model_name else model_name

    def _call(self, prompt: str) -> str:
        r = self._session.post(
            self._url,
            json={
                "model": self._api_model,
                "messages": [{"role": "user", "content": prompt}],
                "options": {"num_predict": 2500},
                "temperature": 0.1,
            },
            timeout=300,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip()


class MistralReviewer(BaseReviewer):
    def __init__(
        self, model_name: str = "mistral/ministral-8b-latest", settings: Settings | None = None
    ):
        super().__init__(model_name, settings)
        import requests

        self._session = requests.Session()
        self._session.headers.update(
            {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.settings.mistral_api_key}",
            }
        )
        self._url = "https://api.mistral.ai/v1/chat/completions"
        self._api_model = model_name.split("/", 1)[1] if "/" in model_name else model_name

    def _call(self, prompt: str) -> str:
        r = self._session.post(
            self._url,
            json={
                "model": self._api_model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 2500,
                "temperature": 0.1,
            },
            timeout=120,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip()


# ──────────────────────────────────────────────────────────────────────────────
# CANON.md parsing & validation
# ──────────────────────────────────────────────────────────────────────────────

_CANON_LINE_RE = re.compile(r"^-\s*(C\d+)\s*:\s*([^—]+)\s*—\s*(.+)$")


def parse_canon_md(path: Path) -> List[CanonFact]:
    """Parse CANON.md into structured facts. Validates format."""
    text = Path(path).read_text(encoding="utf-8")
    facts: List[CanonFact] = []
    for i, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = _CANON_LINE_RE.match(line)
        if not m:
            if line.startswith("-") and ":" in line:
                raise ValueError(
                    f"CANON.md line {i}: invalid format (expected '- C##: LABEL — Description'): {line[:80]}"
                )
            continue
        fid, label, desc = m.groups()
        facts.append(
            CanonFact(id=fid.upper(), label=label.strip(), description=desc.strip(), raw_line=line)
        )
    return facts


def validate_canon_md(path: Path) -> List[str]:
    """Validate CANON.md format. Returns list of warnings/errors."""
    errors: List[str] = []
    facts = parse_canon_md(path)
    seen_ids: set[str] = set()
    for fact in facts:
        if fact.id in seen_ids:
            errors.append(f"Duplicate fact ID: {fact.id}")
        seen_ids.add(fact.id)
        num = int(fact.id[1:])
        if num != len(seen_ids):
            errors.append(f"Non-sequential fact ID: {fact.id} (expected C{len(seen_ids):02d})")
    return errors


# ──────────────────────────────────────────────────────────────────────────────
# Hedging filter & verdict parsing
# ──────────────────────────────────────────────────────────────────────────────

_HEDGE_PATTERNS = [
    r"no violation",
    r"not a violation",
    r"no pre-ch\d violation",
    r"is correct",
    r"no issue",
    r"correct per",
    r"no contradiction",
    r"confirmed post-ch\d",
    r"allowed",
    r"permitted",
    r"as required",
    r"as expected",
]
_HEDGE_RE = re.compile("|".join(_HEDGE_PATTERNS), re.IGNORECASE)
_VIOLATION_RE = re.compile(
    r"violat|contradict|break|inconsist|impli|wrong|stated as|aged \d|instead of",
    re.IGNORECASE,
)
_JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)
_OBJECT_RE = re.compile(
    r'\{\s*"fact"\s*:\s*"([^"]+)"\s*,\s*"quote"\s*:\s*"((?:[^"\\]|\\.)*)"\s*,\s*"why"\s*:\s*"((?:[^"\\]|\\.)*)"\s*\}'
)


def is_hedge(why: str) -> bool:
    """Return True if the 'why' text is a hedge/non-finding."""
    if _HEDGE_RE.search(why):
        return True
    if not _VIOLATION_RE.search(why):
        return True
    return False


def parse_verdict(raw: str) -> Verdict:
    """Parse reviewer output into a typed Verdict. Never raises."""
    try:
        return _verdict_from_dict(json.loads(raw))
    except (json.JSONDecodeError, AttributeError, TypeError):
        pass

    m = _JSON_BLOCK_RE.search(raw)
    if m:
        try:
            return _verdict_from_dict(json.loads(m.group(1)))
        except (json.JSONDecodeError, AttributeError, TypeError):
            pass

    violations: List[Violation] = []
    for match in _OBJECT_RE.finditer(raw):
        fact, quote, why = match.groups()
        if is_hedge(why):
            continue
        violations.append(Violation(fact=fact, quote=quote[:200], why=why[:200]))

    if violations:
        return Verdict(pass_=False, violations=tuple(violations[:10]))

    # Truncated "pass": true is never trusted: the violations array may be incomplete.
    if re.search(r'"pass"\s*:\s*true', raw):
        try:
            data = json.loads(raw)
            if data.get("pass") is True and not data.get("violations"):
                return Verdict(pass_=True, violations=())
        except json.JSONDecodeError:
            pass

    return Verdict(
        pass_=False,
        violations=(Violation(fact="PARSE", quote=raw[:200], why="unparseable verdict"),),
    )


def _verdict_from_dict(data: dict) -> Verdict:
    violations: List[Violation] = []
    for v in data.get("violations", []):
        why = str(v.get("why", ""))
        if is_hedge(why):
            continue
        violations.append(
            Violation(
                fact=str(v.get("fact", "?")),
                quote=str(v.get("quote", ""))[:200],
                why=why[:200],
            )
        )
    return Verdict(pass_=len(violations) == 0, violations=tuple(violations))


class VerdictParseError(ValueError):
    """Reviewer output is not a valid verdict document (schema violation)."""


def _strict_payload(raw: str) -> dict:
    """Validate reviewer output against the strict verdict schema."""
    text = raw.strip()
    m = _JSON_BLOCK_RE.search(text)
    if m:
        text = m.group(1)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise VerdictParseError(f"not valid JSON: {e}") from e
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("pass"), bool)
        or not isinstance(data.get("violations"), list)
    ):
        raise VerdictParseError('expected {"pass": <bool>, "violations": [<objects>]}')
    for v in data["violations"]:
        if not isinstance(v, dict) or not all(
            isinstance(v.get(k), str) and v.get(k) is not None for k in ("fact", "quote", "why")
        ):
            raise VerdictParseError("each violation needs string fact/quote/why")
    return data


def parse_verdict_strict(raw: str) -> Verdict:
    """Parse reviewer output strictly; raises VerdictParseError on garbage."""
    return _verdict_from_dict(_strict_payload(raw))


def _chunk_text(text: str, max_chars: int, overlap: int = 0) -> List[str]:
    """Split long chapter text into chunks at paragraph boundaries.

    A single paragraph longer than ``max_chars`` is hard-split with overlap so
    a violation spanning the cut is still catchable in both chunks.
    """
    if max_chars <= 0 or len(text) <= max_chars:
        return [text]
    overlap = max(0, min(overlap, max_chars // 2))
    chunks: List[str] = []
    current: List[str] = []
    length = 0

    def flush() -> None:
        nonlocal current, length
        if current:
            chunks.append("\n\n".join(current))
        current, length = [], 0

    for para in text.split("\n\n"):
        if len(para) > max_chars:
            flush()
            start = 0
            while start < len(para):
                end = min(start + max_chars, len(para))
                chunks.append(para[start:end])
                if end >= len(para):
                    break
                start = end - overlap
            continue
        if length + len(para) + 2 > max_chars:
            flush()
        current.append(para)
        length += len(para) + 2
    flush()
    return chunks


def _dedupe_violations(violations: List[Violation]) -> List[Violation]:
    """Drop violations repeated across chunks (same fact + quote)."""
    seen: set[tuple[str, str]] = set()
    out: List[Violation] = []
    for v in violations:
        key = (v.fact, v.quote[:120])
        if key in seen:
            continue
        seen.add(key)
        out.append(v)
    return out


# ──────────────────────────────────────────────────────────────────────────────
# Reviewer selection & transient-failure backoff
# ──────────────────────────────────────────────────────────────────────────────


def _model_key(model: str) -> str:
    """Normalize a provider/model slug to its model identifier."""
    return (model or "").strip().lower().split("/")[-1]


def _matches_writer(spec: str, writer: str) -> bool:
    if not writer:
        return False
    w = writer.strip().lower()
    s = spec.strip().lower()
    return s == w or _model_key(s) == _model_key(w)


def _make_reviewer(cls, model_name: str, settings: Settings):
    """Construct a reviewer, passing Settings when the class supports it."""
    try:
        return cls(model_name, settings=settings)
    except TypeError:
        return cls(model_name)


def select_reviewers(writer_model: str, settings: Settings) -> List[BaseReviewer]:
    """Return ordered unique reviewers from config, never using the writer's model."""
    specs = [settings.reviewer_primary, *settings.reviewer_fallback_chain]
    reviewers: List[BaseReviewer] = []
    seen: set[str] = set()

    for spec in specs:
        spec = spec.strip()
        if not spec or _matches_writer(spec, writer_model):
            continue
        key = _model_key(spec)
        if key in seen:
            continue

        low = spec.lower()
        cls: type[BaseReviewer]
        if (
            low == "gemini-2.5-flash-lite" or low.startswith("google_ai_studio/")
        ) and settings.google_ai_studio_api_key:
            cls = FlashLiteReviewer
        elif low.startswith("groq/") and settings.groq_api_key:
            cls = GroqReviewer
        elif low.startswith("mistral/") and settings.mistral_api_key:
            cls = MistralReviewer
        elif low.startswith("ollama/"):
            cls = OllamaReviewer
        else:
            continue

        model_name = spec.split("/", 1)[1] if low.startswith("google_ai_studio/") else spec
        seen.add(key)
        reviewers.append(_make_reviewer(cls, model_name, settings))

    return reviewers


def retry_with_backoff(
    fn: Callable[[], str],
    retries: int,
    base_delay: float,
    cap: float,
    sleep: Callable[[float], None] = time.sleep,
) -> str:
    """Retry a transient reviewer failure with bounded exponential backoff."""
    attempts = max(1, retries + 1)
    for attempt in range(attempts):
        try:
            return fn()
        except Exception:
            if attempt == attempts - 1:
                raise
            delay = min(base_delay * (2**attempt), cap)
            if delay > 0:
                sleep(delay)
    raise RuntimeError("unreachable")


def validate_violations_with_llm(
    violations: List[Violation],
    facts_text: str,
    chapter_text: str,
    settings: Settings,
) -> List[Violation]:
    """Re-verify violations with the primary reviewer to eliminate false positives."""
    if not violations or not settings.google_ai_studio_api_key:
        return violations

    validator = FlashLiteReviewer(settings=settings)
    violations_json = json.dumps([v.to_dict() for v in violations], ensure_ascii=False)
    prompt = f"""You are a strict canon auditor. The following violations were flagged by a smaller model.

CANON FACTS:
{facts_text}

CHAPTER TEXT (first 3000 chars):
{chapter_text[:3000]}...

VIOLATIONS TO VERIFY:
{violations_json}

For each violation, respond with ONLY a JSON array of objects:
[{{"fact": "C##", "confirmed": true/false, "reason": "brief reason"}}]

A violation is CONFIRMED only if the chapter text DIRECTLY CONTRADICTS a declared fact.
Behavior, voice, implied maturity, or confirmed facts are NOT violations.
"""
    try:
        raw = validator._call(prompt)
        m = _JSON_BLOCK_RE.search(raw)
        if m:
            raw = m.group(1)
        results = json.loads(raw)
        confirmed = [
            v
            for v, r in zip(violations, results)
            if isinstance(r, dict) and r.get("confirmed", False)
        ]
        return confirmed
    except Exception:
        return violations


class CanonChecker:
    def __init__(
        self,
        prompt_template: str | None = None,
        settings: Settings | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.settings = settings
        self.prompt_template = prompt_template or PROMPT
        self.sleep = sleep

    def check_chapter(
        self,
        chapter: int,
        writer_model: str,
        facts_text: str,
        chapter_text: str,
        settings: Settings | None = None,
    ) -> tuple[Verdict, str]:
        """Run canon check with the configured reviewer chain and backoff.

        Long chapters are checked in chunks; a reviewer that fails on any chunk
        (transport error or unparseable output) yields its place to the next
        reviewer in the chain. Only when every reviewer fails does this return
        a REVIEWER-DOWN verdict.
        """
        cfg = settings or self.settings or get_settings()
        chunks = _chunk_text(
            chapter_text, cfg.reviewer_max_prompt_chars, cfg.reviewer_chunk_overlap
        )
        reviewers = select_reviewers(writer_model, cfg)

        last_err: str | None = None
        for reviewer in reviewers:
            try:
                merged: List[Violation] = []
                for chunk in chunks:
                    prompt = self.prompt_template.format(facts=facts_text, ch=chapter, text=chunk)
                    raw = retry_with_backoff(
                        lambda: reviewer.check(prompt)[0],
                        retries=cfg.reviewer_retries,
                        base_delay=cfg.reviewer_backoff_seconds,
                        cap=cfg.reviewer_backoff_cap,
                        sleep=self.sleep,
                    )
                    merged.extend(parse_verdict_strict(raw).violations)
                violations = _dedupe_violations(merged)
                verdict = Verdict(pass_=not violations, violations=tuple(violations))
                if not verdict.pass_ and verdict.violations:
                    confirmed = validate_violations_with_llm(
                        list(verdict.violations), facts_text, chapter_text, cfg
                    )
                    verdict = (
                        Verdict(pass_=False, violations=tuple(confirmed))
                        if confirmed
                        else Verdict(pass_=True, violations=())
                    )
                return verdict, reviewer.model_name
            except Exception as e:
                last_err = f"{reviewer.model_name}: {str(e)[:150]}"

        return (
            Verdict(
                pass_=False,
                violations=(
                    Violation(
                        fact="REVIEWER-DOWN", quote="", why=last_err or "all reviewers failed"
                    ),
                ),
            ),
            "none",
        )


# ──────────────────────────────────────────────────────────────────────────────
# Verdict I/O & CLI
# ──────────────────────────────────────────────────────────────────────────────


def log_verdict(
    base_dir: Path,
    chapter: int,
    writer: str,
    reviewer: str,
    verdict: Verdict,
    *,
    text_sha256: str | None = None,
    text_words: int | None = None,
) -> dict:
    """Append to canon_log.jsonl, write the per-chapter verdict, update the registry.

    ``manual_verified`` and ``manual_evidence`` (and any other curated fields)
    in the registry entry are preserved across automated re-checks.
    """
    base_dir = Path(base_dir)
    result: dict = {
        "chapter": chapter,
        "writer": writer,
        "reviewer": reviewer,
        "pass": verdict.pass_,
        "violations": [v.to_dict() for v in verdict.violations],
        "at": datetime.now(timezone.utc).isoformat(),
    }
    if text_sha256 is not None:
        result["text_sha256"] = text_sha256
    if text_words is not None:
        result["text_words"] = text_words

    reviewer_down = any(v.fact == "REVIEWER-DOWN" for v in verdict.violations)
    if reviewer_down:
        result["reviewer_down"] = True

    append_jsonl(base_dir / "canon_log.jsonl", result)
    atomic_write_json(base_dir / "verdicts" / f"canon_verdict_ch{chapter}.json", result)

    reg_path = base_dir / "canon_registry.json"
    reg = read_json_or_default(reg_path, {"chapters": {}})
    reg.setdefault("chapters", {})
    previous = reg["chapters"].get(str(chapter), {})
    status = "REVIEWER-DOWN" if reviewer_down else ("pass" if verdict.pass_ else "FAIL")
    # Never overwrite a manually verified PASS with an infrastructure failure on the same text.
    if (
        reviewer_down
        and previous.get("status") == "pass"
        and previous.get("text_sha256") == text_sha256
    ):
        status = "pass"
    entry = dict(previous)
    entry.update(
        {
            "status": status,
            "reviewer": reviewer,
            "violations": verdict.violation_count,
            "at": result["at"],
        }
    )
    if text_sha256 is not None:
        entry["text_sha256"] = text_sha256
    reg["chapters"][str(chapter)] = entry
    atomic_write_json(reg_path, reg)
    return result


def print_verdict(chapter: int, writer: str, reviewer: str, verdict: Verdict) -> None:
    print(
        f"chapter={chapter} writer={writer} reviewer={reviewer} "
        f"verdict={'PASS' if verdict.pass_ else 'FAIL'} violations={verdict.violation_count}"
    )
    for v in verdict.violations[:10]:
        print(f" - [{v.fact}] {v.why[:160]}")


def _cache_key(ch: int, text_sha: str, facts_sha: str) -> str:
    return f"{ch}:{text_sha}:{facts_sha}"


def _cached_result(hit: dict) -> Verdict:
    return Verdict(
        pass_=bool(hit.get("pass")),
        violations=tuple(Violation(**v) for v in hit.get("violations", [])),
    )


def check_chapter(
    n: int,
    writer: str,
    settings: Settings | None = None,
    use_cache: bool = True,
    quiet: bool = False,
) -> dict:
    """Run canon check on an existing chapter file. Used by CLI and runner.

    Verdicts are cached by (chapter, text SHA-256, CANON.md SHA-256): re-checking
    an unchanged chapter costs no API call. Infrastructure failures
    (REVIEWER-DOWN) are never cached. Pass ``use_cache=False`` to force a fresh
    review.
    """
    cfg = settings or get_settings()
    ch = int(n)
    ch_file = cfg.proj_dir / "chapters" / f"chapter_{ch:02d}.md"
    if not ch_file.exists():
        err_out = sys.stderr if quiet else sys.stdout
        print(f"ERROR: missing chapter file: {ch_file}", file=err_out)
        print("Refusing to write a verdict for a chapter that does not exist.", file=err_out)
        return {
            "chapter": ch,
            "pass": False,
            "reviewer": "none",
            "violations": [{"fact": "MISSING", "quote": "", "why": f"no manuscript at {ch_file}"}],
        }

    facts = (cfg.base_dir / "CANON.md").read_text(encoding="utf-8")
    text = ch_file.read_text(encoding="utf-8")
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    facts_sha = hashlib.sha256(facts.encode("utf-8")).hexdigest()
    cache_file = cfg.base_dir / "verdicts" / "cache.json"
    key = _cache_key(ch, sha, facts_sha)

    if use_cache:
        cache = read_json_or_default(cache_file, {})
        hit = cache.get(key)
        if (
            isinstance(hit, dict)
            and hit.get("reviewer") not in (None, "none")
            and not hit.get("reviewer_down")
        ):
            result = dict(hit)
            result["cached"] = True
            if not quiet:
                print_verdict(ch, writer, str(hit.get("reviewer")), _cached_result(hit))
                print("  (cached: unchanged text and CANON.md, no API call)")
            return result

    verdict, reviewer = CanonChecker(settings=cfg).check_chapter(ch, writer, facts, text, cfg)
    result = log_verdict(
        cfg.base_dir,
        ch,
        writer,
        reviewer,
        verdict,
        text_sha256=sha,
        text_words=len(text.split()),
    )
    if not quiet:
        print_verdict(ch, writer, reviewer, verdict)
    if reviewer != "none" and not result.get("reviewer_down"):
        cache = read_json_or_default(cache_file, {})
        cache[key] = result
        atomic_write_json(cache_file, cache)
    return result


def main() -> None:
    if len(sys.argv) < 2:
        print("usage: python -m scripts.canon_check <chapter> [writer_model]")
        raise SystemExit(2)
    ch = int(sys.argv[1])
    writer = sys.argv[2] if len(sys.argv) > 2 else "unknown"
    result = check_chapter(ch, writer, validate_env_or_die())
    raise SystemExit(0 if result.get("pass") else 1)


if __name__ == "__main__":
    main()
