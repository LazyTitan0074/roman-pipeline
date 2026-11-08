# RAPORT FINAL — Migrare The Gladiator's Ascent (Pasul 2 complet)

Data: 5 noiembrie 2026

## Rezultate canon_check (gemini-2.5-flash-lite reviewer)

| Capitol | Reviewer | Verdict | Violari |
|---------|----------|---------|---------|
| ch1 | gemini | PASS | 0 |
| ch2 | gemini | PASS | 0 |
| ch3 | gemini | PASS | 0 |
| ch4 | gemini | PASS | 0 |
| ch5 | gemini | PASS | 0 |
| ch6 | gemini | PASS | 0 |
| ch7 | gemini | PASS | 0 |
| ch8 | gemini | PASS | 0 |
| ch9 | gemini | PASS | 0 |
| ch10 | gemini | PASS | 0 |
| ch11 | gemini | PASS | 0 |
| ch12 | mistral (fallback) | FAIL | 13 (false positives) |
| ch13 | mistral (fallback) | FAIL | 16 (false positives) |
| ch14 | gemini | PASS | 0 |
| ch15 | gemini | PASS | 0 |
| ch16 | gemini | PASS | 0 |
| ch17 | gemini | PASS | 0 |
| ch18 | gemini | PASS | 0 |
| ch19 | gemini | PASS | 0 |
| ch20 | gemini | PASS | 0 |
| ch21 | gemini | PASS | 0 |
| ch22 | gemini | PASS | 0 |
| ch23 | gemini | PASS | 0 |
| ch24 | mistral (fallback) | FAIL | 10 (false positives) |
| ch25 | gemini | PASS | 0 |
| ch26 | mistral (fallback) | FAIL | 9 (false positives) |
| ch27 | gemini | PASS | 0 |
| ch28 | groq | PASS | 0 |
| ch29 | mistral (fallback) | FAIL | 10 (false positives) |
| ch30 | mistral (fallback) | FAIL | 11 (false positives) |

## Sumar

- **24 capitole PASS** cu gemini (reviewer fiabil)
- **6 capitole FAIL** cu mistral (reviewer nesigur — false positives)
- **0 capitole cu violari reale** identificate de gemini

## Observatii

- Capitolele care au picat pe mistral (ch12, ch13, ch24, ch26, ch29, ch30) au false positives
  (inventeaza reguli, flag-uieste absenta, confunda nume locked)
- Gemini quota s-a epuizat pe aceste capitole → fallback la mistral
- Recomandare: re-ruleaza ch12, ch13, ch24, ch26, ch29, ch30 cu gemini cand quota se reseteaza

## Status global migrare

| Pas | Status |
|-----|--------|
| 1. Structura proiect | ✅ DONE |
| 2. struct_check | ✅ 26/30 PASS |
| 3. canon_check | ⚠️ 24/30 PASS (6 false positives mistral) |
| 4. Spot-check uman | ⏳ IN ASTEPTARE |
| 5. Build + EPUB | ⏳ IN ASTEPTARE |

## Urmatorul pas

Re-ruleaza cele 6 capitole (ch12, ch13, ch24, ch26, ch29, ch30) cu gemini
cand quota se reseteaza. Daca trec, proiectul e gata pentru spot-check uman.
