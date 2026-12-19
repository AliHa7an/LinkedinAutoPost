"""Check a post against the safety/quality rules.

Usage: python scripts/validate.py 2026-09-28 [--new]   (exit 1 on failure; --new = also variety rules for a just-written post)
"""
import sys

from common import build_commentary, load_config, load_post, style_warnings, validate_post

if __name__ == "__main__":
    day = sys.argv[1]
    problems = validate_post(day, new="--new" in sys.argv)
    if problems:
        print(f"FAILED posts/{day}:")
        for p in problems:
            print(f"  - {p}")
        sys.exit(1)
    post = load_post(day)
    for w in style_warnings(post, load_config()["rules"]):
        print(f"STYLE (not blocking, improve if you can): {w}")
    text = build_commentary(post)
    print(f"OK posts/{day}  ({len(text)} chars)\n" + "-" * 60 + f"\n{text}\n" + "-" * 60)
