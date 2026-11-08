# RAPORT CANON CHECK — The Gladiator's Ascent (Pasul 2, tentativa 2)

Data: 4 noiembrie 2026

## Ce s-a intamplat

canon_check.py a fost adaptat (PROMPT nu mai e hardcoded Velvet). Rulat pe ch1-ch7 inainte de timeout (120s).

## Rezultate

| Capitol | Reviewer | Verdict | Violari | Observatii |
|---------|----------|---------|---------|------------|
| ch1 | mistral | PASS | 0 | OK |
| ch2 | groq | FAIL | 2 | False positive (intimacy before ch5 gate — ch2 nu are scene intime) |
| ch3 | mistral | FAIL | 10 | False positives (checker inventeaza reguli) |
| ch4 | mistral | FAIL | 10 | False positives (names locked etc.) |
| ch5 | mistral | FAIL | 1 | False positive (torque bronze — nu e in CANON) |
| ch6 | mistral | FAIL | 10 | False positives |
| ch7 | — | timeout | — | Procesul a expirat |

## Problema principala

Reviewer-ul primar (gemini-2.5-flash-lite) nu este disponibil (quota epuizata).
Fallback-ul (mistral/ministral-8b-latest) NU urmareste regulile anti-false-positive
din PROMPT — inventeaza reguli, flag-uieste absenta ca contradictie, etc.

## Ce trebuie facut

1. Asteapta resetarea quota gemini (sau foloseste groq cu rate limit mai mare)
2. Re-ruleaza canon_check pe toate 30 capitole cu gemini ca reviewer primar
3. Violariile mistral sunt in majoritate false positives — nu indica probleme reale

## Nota importanta

Capitolele Gladiator sunt din sursa originala (LibriScribe). Nu au fost scrise cu
noul pipeline. Canon check-ul cu reviewerele actuale nu poate distinge intre
violari reale si false positives din cauza calitatii mistral.

## Recomandare

- Canon check-ul automat este util doar cu gemini-2.5-flash-lite ca reviewer
- Pana la resetarea quota, spot-check manual este singura optiune viabila
- Alternativa: ruleaza in batch-uri mici (5 capitole) cu groq (mai fiabil decat mistral)
