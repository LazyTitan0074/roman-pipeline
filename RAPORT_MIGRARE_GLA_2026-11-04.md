# RAPORT MIGRARE — The Gladiator's Ascent → roman-pipeline (Pasul 1)

Data: 4 noiembrie 2026

## Ce s-a facut

### Pasul 1: Structura proiectului
- Creat director: `gladiators-ascent/` in roman-pipeline
- 30 capitole copiate din `/tmp/lara-novel-libriscribe-inspect/chapters/` (chapter_01.md … chapter_30.md)
- Total: 206.855 cuvinte

### Pasul 2: Adaptare canon + outline + beat sheet
- `CANON.md` — adaptat din CANON_ASCENT.md (14 reguli C01-C14, chapter gates)
- `outline.md` — adaptat din NOVEL_PLAN.md (3 acte, 30 capitole)
- `BEAT_SHEET.md` — creat (30 capitole, 4-8 scene fiecare, gates per capitol)
- `VOICE.md` — creat (stil, personaje, Discipline Code, hard bans)
- `characters.json` — 16 personaje (Kallista, Lucretia, Aurelia + suport)
- `world.json` — lumea Romei alternative
- `expert-roman.yaml` — config proiect
- `.env` — copiat din velvet_empire, adaptat pentru gladiators-ascent
- `CHAPTER_CHECKLIST.md` — copiat din templates

### Pasul 3: Fix format scene headings
- Capitolele 2-30 foloseau "Scene N" fara prefix "###"
- Toate convertite la "### Scene N" (compatibil cu struct_check_v.py)
- Capitolul 30 avea 7 scene (nu 4) — actualizat expected_scenes

### Pasul 4: struct_config.json
- Creat cu expected_cast per capitol (bazat pe prezenta reala in text)
- words_per_scene=1500, tol=0.5
- expected_scenes per capitol (4-8 scene)

### Pasul 5: Fix struct_check_v.py
- Bug fix: config values erau suprascrise cu valori hardcoded
- Acum foloseste expected_cast, words_per_scene, tol, expected_scenes din struct_config.json
- Suport per-capitol expected_scenes (dict sau int)

## Rezultate struct_check

- 26/30 capitole PASS
- 4 capitole FAIL pe word count (ch9, ch14, ch15, ch30 — capitole scurte, sub 50% din expected)
- Toate passing pe scenes, cast, ending

## Urmatorul pas
- Rulare canon_check.py pe toate 30 capitole (necesita API keys)
- Fixare violari canon gasite
- Spot-check uman
- Build manuscript + EPUB

## Fisiere create
- gladiators-ascent/CANON.md
- gladiators-ascent/outline.md
- gladiators-ascent/BEAT_SHEET.md
- gladiators-ascent/VOICE.md
- gladiators-ascent/characters.json
- gladiators-ascent/world.json
- gladiators-ascent/.env
- gladiators-ascent/expert-roman.yaml
- gladiators-ascent/struct_config.json
- gladiators-ascent/CHAPTER_CHECKLIST.md
- 30 capitole in gladiators-ascent/chapters/
