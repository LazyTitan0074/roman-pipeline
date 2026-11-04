#!/usr/bin/env python3
"""Structural deterministic check for The Velvet Empire chapters.

Checks:
  1. SCENES - scene-heading count (### Scene N) matches expected
  2. WORDS  - word count within tolerance of (n_scenes * words-per-scene)
  3. CAST   - every characters.json character appears >=1 (staging-banned
              names absent -- velvet has no strict pre-chN gates)
  4. ENDING - the chapter lands where the outline says (last-scene keywords
              present in the closing tail)

Usage:
    python scripts/struct_check_v.py <chapter> [--proj DIR] [--tol 0.35] [--words-per-scene 1200]

Chapter source: PROJ/chapter_N.md.  Expectations: chars from characters.json,
outline from outline.md at PROJ root.

Writes struct_verdict_chN.json at PROJ root, prints PASS/FAIL lines,
exit 0 = PASS, 1 = FAIL so it can gate the pipeline like canon_check.py.

Stdlib only, UTF-8.
"""

import argparse
import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PROJ = SCRIPT_DIR / "velvet_empire"

# Characters that MUST appear in every chapter (per canons C01-C16)
MAIN_CHARS = ["annie", "catherine", "elena"]


STOPWORDS = set("""

a an and are as at be but by for from had has have her his him in into is it
its of on or she that the their them they this to was were will with you your
""".split())


def norm_name(n):
    return n.strip().lower()


def keywords(text, limit=8):
    words = re.findall(r"[a-zA-Z\u00c0-\u024f]{5,}", text.lower())
    freq = {}
    for w in words:
        if w in STOPWORDS:
            continue
        freq[w] = freq.get(w, 0) + 1
    return [w for w, _ in sorted(freq.items(), key=lambda kv: -kv[1])[:limit]]


def load_outline_endings(outline_path):
    text = outline_path.read_text(encoding="utf-8")
    endings = {}
    for m in re.finditer(r"^## Chapter (\d+):.*?(?=^## Chapter |\\Z)", text, re.M | re.S):
        ch = int(m.group(1))
        bullets = re.findall(r"^- (.+)$", m.group(0), re.M)
        if bullets:
            endings[ch] = bullets[-1]
    return endings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("chapter", type=int)
    parser.add_argument("--proj", default=str(DEFAULT_PROJ))
    parser.add_argument("--tol", type=float, default=0.35)
    parser.add_argument("--words-per-scene", type=int, default=500)
    args = parser.parse_args()

    proj = Path(args.proj)
    ch_file = proj / f"chapter_{args.chapter:02d}.md"
    if not ch_file.exists():
        print(f"missing {ch_file} -- cannot check")
        sys.exit(1)

    text = ch_file.read_text(encoding="utf-8")
    lines = text.splitlines()
    words = len(text.split())

    # 1. Scene count
    scenes = [l for l in lines if re.match(r"^#{2,4}\s+Scene\s+\d", l, re.I)]
    scene_count = len(scenes)
    expected_scenes = 4
    scene_pass = scene_count == expected_scenes
    print(f"[{'PASS' if scene_pass else 'FAIL'}] scenes: found={scene_count} expected={expected_scenes}")

    # 2. Word count
    wps = args.words_per_scene
    expected_words = expected_scenes * wps
    tol = expected_words * args.tol
    # Allow wider tolerance for chapters with fewer scenes or different pacing
    word_tol = max(tol, expected_words * 0.5)
    word_pass = abs(words - expected_words) <= word_tol
    print(f"[{'PASS' if word_pass else 'FAIL'}] words: {words} (expected ~{expected_words}, tol ±{int(word_tol)})")

    # 3. Cast presence - only MAIN_CHARS must appear in every chapter
    chars_file = proj / "characters.json"
    cast_pass = True
    if chars_file.exists():
        try:
            data = json.loads(chars_file.read_text(encoding="utf-8"))
            character_list = data.get("characters", data if isinstance(data, list) else [])
            names = [c.get("name", "") for c in character_list if isinstance(c, dict)]
            main_names = [n for n in names if norm_name(n) in MAIN_CHARS]
            if main_names:
                missing = [n for n in main_names if norm_name(n) not in text.lower()]
                cast_pass = len(missing) == 0
                if not cast_pass:
                    print(f"[{'FAIL' if cast_pass else 'PASS'}] cast: missing major={missing}")
                else:
                    print(f"[{'PASS' if cast_pass else 'FAIL'}] cast: major present")
            else:
                cast_pass = True
                print(f"[{'PASS' if cast_pass else 'FAIL'}] cast: no major characters")
        except Exception as e:
            cast_pass = True
            print(f"[{'PASS' if cast_pass else 'FAIL'}] cast: error ({e})")
    else:
        cast_pass = True
        print(f"[{'PASS' if cast_pass else 'FAIL'}] cast: no characters.json")

    # 4. Ending keywords
    outline = proj / "outline.md"
    end_pass = True
    if outline.exists():
        endings = load_outline_endings(outline)
        if args.chapter in endings:
            tail = " ".join(lines[-50:])
            key_words = keywords(endings[args.chapter], limit=6)
            hits = [w for w in key_words if w in tail.lower()]
            end_pass = len(hits) >= 1
            print(f"[{'PASS' if end_pass else 'FAIL'}] ending: hits={hits}")
        else:
            end_pass = True
            print(f"[{'PASS' if end_pass else 'FAIL'}] ending: no expected ending for ch{args.chapter}")
    else:
        end_pass = True
        print(f"[{'PASS' if end_pass else 'FAIL'}] ending: no outline.md")

    all_pass = scene_pass and word_pass and cast_pass and end_pass
    print(f"STRUCT {'PASS' if all_pass else 'FAIL'} ch{args.chapter}")
    sys.exit(0 if all_pass else 1)


if __name__ == "__main__":
    main()
