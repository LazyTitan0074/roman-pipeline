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
│   ├── CANON.md              <- canonical story facts + chronology gates (C01-C15)
│   ├── VOICE.md              <- character voices reference
│   ├── BEAT_SHEET.md         <- 4-scene beat structure per chapter
│   ├── characters.json       <- character roster (Annie, Catherine, Elena, ...)
│   ├── world.json            <- worldbuilding facts
│   ├── outline.md            <- chapter-by-chapter event outline
│   ├── canon_registry.json   <- per-chapter status (status, reviewer, violations)
│   ├── canon_verdict_chN.json <- machine-readable canon verdict for chapter N
│   ├── canon_log.jsonl       <- append-only verification log
│   ├── chapter_01.md through chapter_10.md  <- complete manuscript (all 10 chapters)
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
| Canon checker | `scripts/canon_check.py` (python) | Compliance with CANON.md rules C01-C15 |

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

### Chapter status (verified 2026-11-04)

All ten chapters exist in the project root. Each chapter's file hash matches the
`text_sha256` in its canon verdict and in `canon_registry.json`; every chapter is
`pass` with `manual_verified: true`. Total manuscript: **24,667 words**.

| Chapter | Title | Words | Scenes | Registry | Human |
|---------|-------|-------|--------|----------|-------|
| ch1 | The Rescue | 1901 | 4 | pass | verified |
| ch2 | The Brat | 2603 | 4 | pass | verified |
| ch3 | The Dinner | 2650 | 4 | pass | verified |
| ch4 | The Penthouse | 2976 | 4 | pass | verified |
| ch5 | The Secret | 2038 | 4 | pass | verified |
| ch6 | The Correction | 2512 | 4 | pass | verified |
| ch7 | The Drunk Kiss | 2145 | 4 | pass | verified |
| ch8 | The Double Spanking | 2552 | 4 | pass | verified |
| ch9 | The FBI Agent | 2937 | 4 | pass | verified |
| ch10 | The Fallout | 2353 | 4 | pass | verified |

**Canon checker:** targets *The Velvet Empire*, enforces `reviewer != writer`,
writes `text_sha256` into every verdict, and refuses to write a verdict for a
missing chapter. `canon_check.py` overwrites the registry entry, so the
`manual_verified` / `manual_evidence` fields must be re-applied after any rerun.

**Remaining gate:** the human spot-check (Vlad) has not been signed off for the
assembled book yet. Do **not** run the build or generate the EPUB until then.

---

## 6. WHAT WILL BE DONE NEXT

### Approved cleanup (2026-11-04)

1. Push `master` and all tags to GitHub over SSH.
2. Keep CI on the real branch (`master`).
3. Keep this briefing and `README.md` in sync with reality.
4. Remove the obsolete standalone build scripts (`build_all.py`,
   `build_final.py`, `build_manuscript.py`, `assemble_repo.py`); `scripts/build.py`
   is the only build entry point used by the CLI.
5. Archive the legacy non-git folder `/home/vlad/novels/the-velvet-empire/`.
6. Commit the Glass Crown `publish/` assets and `scripturi/gen_misto.py` to its
   private repo.

### After the human spot-check

1. Run `roman-pipeline build` for *The Velvet Empire*.
2. Verify the EPUB and record the final word count.
3. Re-verify and rebuild the *The Glass Crown* EPUB from the current manuscript.

---

## 7. CANON RULES (binding)

These rules are enforced by the canon checker. **Only DECLARED facts in CANON.md count.** Behavior or implied traits are never violations. Any contradiction in a declared fact = reject, no smoothing.

### Character rules

- **Catherine** is clinical and quiet. She never raises her voice (C12). She never says "I love you" (C14). She never uses a gun or a goon to solve a problem (C11). She feels nothing for Richard (C15).
- **Annie** never says "I love you" (C14). She is provocative but starved for structure. She says "I am yours" for the first time only after Catherine's correction in **ch8** (C13). Her first "Mommy" slip is in **ch4** (C01).
- **Elena** is Annie's best friend and Catherine's stepdaughter (C03). She gets drunk at the **ch7** party and kisses Annie (C10). She is not married.
- **Richard** is a non-entity trophy husband. He may be discussed in dialogue or backstory, but he is never staged: no presence, no dialogue, no reaction (C04/C15).
- **Cole** appears and is named only from **Chapter 9** onward. Any mention of Cole before ch9 is a violation (C05).

### Timeline rules

- **C05 (Cole):** Cole may be named or appear only from ch9 onward. No "hints" and no name-drop in ch1–8. A vague reference to "her past" without the name is not a violation.
- **C04/C15 (Richard):** Richard is never physically present, never speaks, never reacts. Mentioning him in backstory/dialogue is allowed; staging him is a violation.
- **C13/C10 (Ownership):** Annie says "I am yours" only from ch8 onward, after Catherine's correction. Before ch8 she may flirt or provoke but must not claim ownership. Catherine saying "You are mine" is allowed in ch2 and ch4.
- **C12 (Voice):** Catherine never raises her voice. A shouted or yelled line by Catherine is a violation.
- **C11 (Power):** A car used as transport is allowed. Thugs carrying weapons is not a violation. Catherine directing armed security to control, threaten, or intimidate someone IS a violation.
- **C14 (Never say "I love you"):** Neither Catherine nor Annie says "I love you" in any chapter.
- **C08 (Reveal):** Annie learns that Catherine is Elena's stepmother in **ch3**, at the dinner. After the reveal, later references are correct.
- **C09 (The dynamic):** Annie's safeword "Red" exists and is honoured; she almost never uses it because structure is her safety.
- **C06 (The rescue):** The rescue happens in ch1; Catherine handles the thugs personally, without weapons. A chapter that contradicts who saved whom is a violation.
- **C01 (Mommy):** The word "Mommy" does not appear before ch4. First slip is in ch4; afterwards it becomes a constant.

### Timing gate

For the chapter currently being checked, anything allowed "from chapter N onward" is correct when the checked chapter >= N. Do not call a chapter "pre-chN" when N >= 1.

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
    "1": {"status": "pass", "reviewer": "gemini-2.5-flash-lite", "violations": 0,
          "text_sha256": "<sha256 of the exact text that was checked>", "at": "<iso timestamp>"}
  }
}
```

A `pass` is only valid while `text_sha256` matches the current chapter file. If the file changes,
the entry is stale and must be re-checked. Other statuses used during reconciliation:
`stale`, `invalid`, `missing`, `not_started`.

Both `canon_check.py` and `struct_check_v.py` update this file automatically.

---

## 10. WHAT TO DO RIGHT NOW

The manuscript is complete. Do not rewrite chapters.

1. **Wait for the human spot-check.** Vlad reviews ch1, ch7–ch8 and ch10 in the
   actual files before anything is built.
2. **Do not run `canon_check.py` casually.** It replaces the registry entry and
   erases `manual_verified` / `manual_evidence`. If a rerun is required, restore
   those fields with evidence afterwards.
3. **After sign-off**, run `roman-pipeline build` and verify the EPUB.
4. **Report** the build output, EPUB location and final word count.

The audit in `AUDIT_2026-11-04.md` records how the earlier problems were fixed;
it is history, not a to-do list.

**Report back with concrete file contents and command output. Do not stop after writing a summary. Do not re-summarize what you already said. Do not stop if a step is ambiguous — ask one short question at a time.**
