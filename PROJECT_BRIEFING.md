# PROJECT BRIEFING — The Velvet Empire (roman-pipeline)

You are an autonomous agent working on a book-building pipeline. Read this document fully before touching anything. You will be given a task; you will execute it and report back with concrete file contents and command output, not summaries of what you did.

---

## 0. HOW TO BEHAVE

- Talk to the user in casual Romanian WITHOUT diacritics (s, t, a, i instead of accented forms). This briefing is in English because all project files are in English.
- Write ALL files, prompts, code, comments, and story text in ENGLISH.
- Never claim something passed, worked, or was saved unless you ran the command and read the real output. Show the relevant output lines.
- Never print, log, or commit API keys. Use placeholders.
- Ask before deleting files, overwriting chapters, or changing `.env`.
- Do not change which models are configured in `.env`. Vlad chooses models.
- If a step is ambiguous or a rule seems contradictory, ask one short question at a time.

---

## 1. THE PROJECT

Vlad writes English novellas with an automated pipeline. The current book is **The Velvet Empire**. It has 10 chapters planned, adult characters only, all interactions consensual.

The pipeline is the repo **roman-pipeline** at `/home/vlad/roman-pipeline` (github.com/LazyTitan0074/roman-pipeline), built on LibriScribe. The project folder is `/home/vlad/roman-pipeline/velvet_empire`.

**DO NOT reuse the old scripts** in `/home/vlad/novels/the-velvet-empire/scripturi/`. Keep only the chapter texts and canon facts from the new pipeline location.

### File layout

```
/home/vlad/roman-pipeline/                          <- repo root (Romania pipeline)
├── scripts/
│   ├── cli.py                <- main CLI (init, config, check, chapter, build, verify)
│   ├── canon_check.py        <- canon checker (python scripts.canon_check)
│   ├── capitol_runner.py     <- chapter writer + retry wrapper
│   ├── struct_check_v.py     <- structural check (scene count, words, cast, ending)
│   ├── config.py             <- pydantic settings (BASE_DIR, PROJ_DIR, keys)
│   └── ...                   <- build, verify, logs, etc.
├── velvet_empire/
│   ├── .env                  <- environment variables (keys, paths, models)
│   ├── CANON.md              <- canonical story facts (C01-C16, locked objects)
│   ├── VOICE.md              <- character voices reference
│   ├── BEAT_SHEET.md         <- 4-scene beat structure per chapter
│   ├── characters.json       <- character roster (Annie, Catherine, Elena, ...)
│   ├── world.json            <- worldbuilding facts
│   ├── outline.md            <- chapter-by-chapter event outline
│   ├── canon_registry.json   <- per-chapter status (status, reviewer, violations)
│   ├── canon_verdict_chN.json <- machine-readable canon verdict for chapter N
│   ├── canon_log.jsonl       <- append-only verification log
│   ├── chapter_01.md through chapter_08.md  <- chapter texts (current state)
│   └── (scenes/ may appear for intermediate artifacts)
├── venv/                     <- Python virtual environment (python 3.14)
└── README.md                 <- pipeline command reference
```

**Key env vars in `.env`:** `BASE_DIR`, `PROJ_DIR`, `PROJECT_NAME`, `NUM_CHAPTERS`, `GOOGLE_AI_STUDIO_API_KEY`, `GROQ_API_KEY`, `MISTRAL_API_KEY`, `OPENROUTER_API_KEY`, `WRITER_PROVIDER`, `WRITER_MODEL`, `WRITER_FALLBACK_CHAIN`, `REVIEWER_PRIMARY`, `REVIEWER_FALLBACK_CHAIN`, `MAX_ATTEMPTS`, `PROJECTS_DIR`, `LIBRISCRIBE_PROJECT_NAME`.

Run commands from `/home/vlad/roman-pipeline` (repo root). Activate venv: `cd /home/vlad/roman-pipeline && source venv/bin/activate`.

---

## 2. WHO DOES WHAT

| Role | Model/Tool | Responsibility |
|------|-----------|----------------|
| Writer | `OLLAMA/qwen2.5:7b` (local, primary) | Generates chapter text from beat sheet + canon |
| Writer fallback | `OPENROUTER/glm-4.6` or other configured | Secondary writer if local fails |
| Reviewer (primary) | `GEMINI-2.5-FLASH-LITE` (Google AI Studio) | Canon judgment on chapter text |
| Reviewer fallback | `OLLAMA/qwen2.5:7b`, then `GROQ/gpt-oss-120b`, then `MISTRAL/ministral-8b` | If primary reviewer fails or returns ambiguous |
| Human spot-check | **Vlad** (the user) | Mandatory final review — reviewers miss ~50%. Never skip. |
| Structural checker | `scripts/struct_check_v.py` (python) | Scene count, word count, cast presence, ending keywords |
| Canon checker | `scripts/canon_check.py` (python) | Compliance with CANON.md rules C01-C16 |

**Rule: reviewer model must differ from writer model.** The primary reviewer (gemini-2.5-flash-lite) must never be the same model that wrote the chapter.

---

## 3. WHERE THINGS HAPPEN

- **Project directory:** `/home/vlad/roman-pipeline/velvet_empire`
- **Chapters:** stored as `chapter_01.md` through `chapter_NN.md` in the project root
- **Canon facts:** `CANON.md`
- **Structural verdict:** `struct_verdict_chN.json` (written by `struct_check_v.py`)
- **Canon verdict:** `canon_verdict_chN.json` (written by `canon_check.py`)
- **Registry:** `canon_registry.json` (updated by both checkers)
- **Log:** `canon_log.jsonl` (append-only)

---

## 4. HOW THINGS ARE DONE

### 4.1 Chapter workflow

1. **Write chapter text** — either by pipeline (`roman-pipeline chapter N`) or manually (copy of the provided text).
2. **Canonical check** — run `scripts/canon_check.py` or `roman-pipeline check N`.
   - Reviewer differs from writer.
   - Any canon violation = **reject**, no smoothing.
3. **Structural check** — run `scripts/struct_check_v.py N`.
   - Scene count = expected (4 scenes/chapter).
   - Word count within tolerance.
   - Major characters present (Annie, Catherine, Elena).
   - Ending keywords present (from outline.md).
   - Exit 0 = PASS, 1 = FAIL.
4. **Update registry** — `canon_registry.json` is updated by both checkers with `status`, `reviewer`, `violations`.
5. **Human spot-check** — Vlad reviews the chapter file directly before it is considered final. This step is mandatory.

### 4.2 Commands

| Command | Description |
|---------|-------------|
| `python scripts/cli.py config` | Show current configuration |
| `python scripts/canon_check.py N` | Canon check on chapter N (legacy CLI) |
| `python scripts/cli.py check N --writer <model>` | Canon check via CLI |
| `python scripts/struct_check_v.py N --proj velvet_empire` | Structural check |
| `python scripts/cli.py chapter N` | Pipeline: write + canon check + retry |
| `python scripts/cli.py build --target all` | Build manuscript, format, epub |

### 4.3 Checking a chapter

Use the canonical checker for the verdict. The structural checker is for shape only. Both must pass before advancing.

---

## 5. CURRENT STATE

**Book:** The Velvet Empire (10 chapters planned)
**Project:** `/home/vlad/roman-pipeline/velvet_empire`

### Chapter status (AUDITED 2026-11-04 — supersedes older tables)

> **Read `AUDIT_2026-11-04.md` before trusting any status below.** The previous
> table in this file claimed ch1–ch8 existed and had been checked; that was false.

| Chapter | Title | File | Words | Scenes | Registry status | Reality |
|---------|-------|------|-------|--------|-----------------|---------|
| ch1 | The Rescue | yes | 2481 | 4 | stale | verdict older than text; prose needs rewrite |
| ch2 | The Brat | yes | 2511 | 4 | stale | verdict older than text; "I am yours" before ch8 |
| ch3 | The Dinner | yes | 2639 | 4 | stale | verdict older than text; Richard staged (C04/C15) |
| ch4 | The Penthouse | yes | 2956 | 4 | stale | verdict older than text; "I am yours" before ch8 |
| ch5 | The Secret | yes | 1919 | 4 | invalid | confirmed false negative: Cole (C05) + "I am yours" |
| ch6 | The Correction | **no** | — | — | missing | only an invalid draft in `velvet_empire/velvet_empire/` |
| ch7 | The Drunk Kiss | **no** | — | — | missing | no manuscript |
| ch8 | The Double Spanking | **no** | — | — | missing | no manuscript |
| ch9 | The FBI Agent | no | — | — | not_started | — |
| ch10 | The Fallout | no | — | — | not_started | — |

**Verified chapter files:** only `chapter_01.md` through `chapter_05.md` exist in
the project root. There are orphan `canon_verdict_ch6..8.json` files with no
manuscript.

**Canon checker (fixed 2026-11-04):** the prompt now targets *The Velvet Empire*
(previously it said *The Glass Crown* and used Lara/Elowen/Leah gates), enforces
`reviewer != writer`, writes `text_sha256` into every verdict, and refuses to
write a verdict for a missing chapter. Existing verdicts for ch1–5 must be
re-run before they are trusted.

---

## 6. WHAT WILL BE DONE NEXT

### Priority order (per user instruction)

1. **ch1 canon** — fix the canon violation (C06 or C13, see below) and re-run checks
2. **ch2** — align with canon
3. **ch3** — align with canon
4. **ch4** — align with canon
5. **ch5** — align with canon
6. **ch6** — align with canon
7. **ch7** — align with canon
8. **ch8** — align with canon
9. **ch9** — The FBI Agent
10. **ch10** — The Fallout

### Immediate tasks (for this session)

1. Fix the canon violation in ch1 (C06 or C13, see below)
2. Re-run canon_check and struct_check on ch1
3. Once ch1 passes both, mark registry `[pass]` and proceed to ch2
4. Continue in priority order (2, 3, 4, …) until a chapter fails
5. After all chapters pass, build the manuscript and EPUB

---

## 7. CANON RULES (binding)

These rules are enforced by the canon checker. **Only DECLARED facts in CANON.md count.** Behavior or implied traits are never violations. Any contradiction in a declared fact = reject, no smoothing.

### Character rules

- **Catherine** is clinical and quiet. She never raises her voice (C12). She never says "I love you" (C14). She never uses a weapon or a goon (C11). She shows no affection toward Richard (C15).
- **Annie** never says "I love you" (C14). She is provocative but starved for structure. She says "I am yours" only after Catherine's correction (C13).
- **Elena** is Annie's best friend; she is drunk at the party (ch4). She is the stepdaughter of Catherine.
- **Richard** is a non-entity — zero presence in the text.
- **Cole** appears from Chapter 9 onward only. Any mention of Cole before ch9 is a violation (C05).
- **Sera** is named only in ch9 Lara-context scenes (C15).

### Timeline rules

- **C11 (Armed control):** Cars as transport are allowed. Only armed goons or guns as tools of control violate C11.
- **C12 (Voice):** Catherine never raises her voice. A shouted line by Catherine is a real violation.
- **C13 (Annie's submission):** Annie says "I am yours" after Catherine's correction (ch8). Before ch8, Annie may flirt or provoke, but must not claim ownership until Catherine's correction.
- **C14 (Never say "I love you"):** Neither Catherine nor Annie says "I love you" in any chapter.
- **C15 (Richard):** Richard is a non-entity — zero presence. Never a plot driver, never shown affection toward him.
- **C16 (Mira/Vela):** Mira and Vela appear from ch4 onward. Before ch4, they must not appear or be named (except vague "eastern-host" rumors in ch1-3).
- **C10 (Kiss claim):** The "you are mine" claim belongs to Catherine (ch2, ch4). Elena's kiss is a separate event (ch7). Also, Annie saying "I am yours" before Catherine's correction (ch8) is a violation.
- **C06 (The rescue):** The rescue event (ch1) is established. If a chapter contradicts the rescue, the checker flags it (e.g. mentioning a different rescue, or a contradiction in who saved whom).
- **C09 (Brothel clients):** Pre-ch4 brothel clients must be young/experienced, rushed/clumsy, and never tend to the client's pleasure. A tender/attentive client before ch4 IS a C09 violation.
- **C05 (Cole):** Cole appears from ch9 onward only. Any mention of Cole before ch9 IS a violation.
- **C15 (Sera):** Sera is named only in ch9 Lara-context scenes. Any mention of Sera before ch9 IS a violation.
- **C07 (Elowen):** Elowen appears/interacts with Leah in ch1 (Red Velvet Inn recognition) — CORRECT per C07. Never flag Elowen under C08.
- **C08 (Lara):** Lara (Elowen) has no appearance, no name, no messages before ch4. After ch4, Lara may interact without naming (pronouns, "you", titles) — CORRECT, never flag under C08.

### Timing gate

For the chapter currently being checked, the checker must NOT claim the chapter is "pre-chN" when N >= 1. Everything allowed "from this chapter onward" is correct.

---

## 8. STRUCTURAL RULES

Encoded in `struct_check_v.py`:

1. **Scenes:** Exactly 4 scenes per chapter (heading `### Scene N`, or `## Scene N` as in ch8).
2. **Words:** Within 50% of `4 × words-per-scene` tolerance (default words-per-scene = 500, so range 1000–3000).
3. **Cast:** Major characters (Annie, Catherine, Elena) must each appear at least once.
4. **Ending:** The last key events from the outline appear in the closing tail (at least 1 of the top-6 keywords).

---

## 9. CANON REGISTRY FORMAT

`canon_registry.json` is a JSON object with chapter number keys:

```json
{
  "chapters": {
    "1": {"status": "pass", "reviewer": "gemini-2.5-flash-lite", "violations": 0},
    "2": {"status": "fail", "reviewer": "mistral/ministral-8b-latest", "violations": 3}
  }
}
```

Both `canon_check.py` and `struct_check_v.py` update this file automatically.

---

## 10. WHAT TO DO RIGHT NOW

0. **Read `AUDIT_2026-11-04.md` first.** It supersedes the old status claims in
   this document (ch6–8 do not exist; ch1–5 verdicts are stale or invalid).
1. **Read this document fully** — you have everything you need to act.
2. **Check current state** — run `scripts/struct_check_v.py` and `scripts/canon_check.py` on each chapter to verify the latest status.
3. **Fix ch1 canon** — identify the violation (likely C06 or C13), rewrite the chapter text, re-run checks.
4. **Proceed in priority order** — ch2, ch3, ch4, ch5, ch6, ch7, ch8, ch9, ch10.
5. **After each chapter passes both checks**, update `canon_registry.json` and move to the next.
6. **Report** — when all chapters are done, show the registry and the build command.

**Report back with concrete file contents and command output. Do not stop after writing a summary. Do not re-summarize what you already said. Do not stop if a step is ambiguous — ask one short question at a time.**
