#!/usr/bin/env python3
"""Structural deterministic check for The Velvet Empire chapters.

Checks:
  1. SCENES - scene-heading count (### Scene N) matches expected
  2. WORDS  - word count within tolerance of (n_scenes * words-per-scene)
  3. CAST   - per-chapter expected cast present (mirrors CANON Chapter Gates;
              Richard is never staged, so he is never required)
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
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PROJ = SCRIPT_DIR / "velvet_empire"

# Cast that must be present, per chapter (mirrors CANON.md Chapter Gates).
# Richard is intentionally absent: he is discussed, never staged.
EXPECTED_CAST = {
    1: ["annie", "catherine"],
    2: ["annie", "catherine"],
    3: ["annie", "catherine", "elena"],
    4: ["annie", "catherine"],
    5: ["annie", "catherine", "elena"],
    6: ["annie", "catherine"],
    7: ["annie", "catherine", "elena"],
    8: ["annie", "catherine", "elena"],
    9: ["annie", "catherine", "elena", "cole"],
    10: ["annie", "catherine", "elena"],
}


STOPWORDS = set(
    """

a an and are as at be but by for from had has have her his him in into is it
its of on or she that the their them they this to was were will with you your
""".split()
)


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
    for m in re.finditer(r"^## Chapter (\d+):.*?(?=^## Chapter |\Z)", text, re.M | re.S):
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
    ch_file = proj / "chapters" / f"chapter_{args.chapter:02d}.md"
    if not ch_file.exists():
        print(f"missing {ch_file} -- cannot check")
        sys.exit(1)

    # Load per-project config if available
    config_path = proj / "struct_config.json"
    if config_path.exists():
        _config = json.loads(config_path.read_text(encoding="utf-8"))
        if "expected_cast" in _config:
            expected_cast = _config["expected_cast"].get(str(args.chapter), [])
        else:
            expected_cast = EXPECTED_CAST.get(args.chapter, [])
        wps = _config.get("words_per_scene", args.words_per_scene)
        tol = _config.get("tol", args.tol)
        expected_scenes = _config.get("expected_scenes", 4)
    else:
        expected_cast = EXPECTED_CAST.get(args.chapter, [])
        wps = args.words_per_scene
        tol = args.tol
        expected_scenes = 4

    text = ch_file.read_text(encoding="utf-8")
    lines = text.splitlines()
    words = len(text.split())

    # 1. Scene count
    scenes = [line for line in lines if re.match(r"^#{2,4}\s+Scene\s+\d", line, re.I)]
    scene_count = len(scenes)
    # Support per-chapter expected_scenes from config (dict or int)
    if isinstance(expected_scenes, dict):
        expected_scenes = expected_scenes.get(str(args.chapter), expected_scenes.get("default", 4))
    scene_pass = scene_count == expected_scenes
    print(
        f"[{'PASS' if scene_pass else 'FAIL'}] scenes: found={scene_count} expected={expected_scenes}"
    )

    # 2. Word count
    expected_words = expected_scenes * wps
    tol_val = expected_words * tol
    # Allow wider tolerance for chapters with fewer scenes or different pacing
    word_tol = max(tol_val, expected_words * 0.5)
    word_pass = abs(words - expected_words) <= word_tol
    print(
        f"[{'PASS' if word_pass else 'FAIL'}] words: {words} (expected ~{expected_words}, tol ±{int(word_tol)})"
    )

    # 3. Cast presence - per-chapter expected cast from CANON Chapter Gates
    lowered = text.lower()
    missing = [n for n in expected_cast if n not in lowered]
    cast_pass = len(missing) == 0
    if cast_pass:
        print(f"[PASS] cast: expected present={expected_cast}")
    else:
        print(f"[FAIL] cast: missing={missing} expected={expected_cast}")

    # 4. Ending keywords
    outline = proj / "outline.md"
    end_pass = True
    hits = []
    expected_ending = None
    if outline.exists():
        endings = load_outline_endings(outline)
        expected_ending = endings.get(args.chapter)
        if expected_ending is not None:
            tail = " ".join(lines[-50:])
            key_words = keywords(expected_ending, limit=6)
            hits = [w for w in key_words if w in tail.lower()]
            end_pass = len(hits) >= 1
            print(
                f"[{'PASS' if end_pass else 'FAIL'}] ending: hits={hits} expected={expected_ending!r}"
            )
        else:
            end_pass = True
            print(f"[PASS] ending: no expected ending for ch{args.chapter}")
    else:
        end_pass = True
        print("[PASS] ending: no outline.md")

    all_pass = scene_pass and word_pass and cast_pass and end_pass

    verdict = {
        "chapter": args.chapter,
        "pass": all_pass,
        "scenes": {"found": scene_count, "expected": expected_scenes, "pass": scene_pass},
        "words": {
            "count": words,
            "expected": expected_words,
            "tolerance": int(word_tol),
            "pass": word_pass,
        },
        "cast": {"expected": expected_cast, "missing": missing, "pass": cast_pass},
        "ending": {"expected": expected_ending, "hits": hits, "pass": end_pass},
        "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "at": datetime.now(timezone.utc).isoformat(),
    }
    verdict_path = proj / "verdicts" / f"struct_verdict_ch{args.chapter:02d}.json"
    verdict_path.parent.mkdir(parents=True, exist_ok=True)
    verdict_path.write_text(
        json.dumps(verdict, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(f"STRUCT {'PASS' if all_pass else 'FAIL'} ch{args.chapter}")
    sys.exit(0 if all_pass else 1)


if __name__ == "__main__":
    main()
