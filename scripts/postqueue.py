"""Post queue helpers.

Fresh first: each morning Claude writes TODAY's post (posts/<today>/), so it can cover current news,
and that is what publishes at 3 PM. Older unpublished posts form a fallback pool: if today's post
is missing (generation failed), the OLDEST waiting one is published instead, so a day is never lost.

  python postqueue.py pick [today]       -> folder to publish today (empty if none)
  python postqueue.py next-date [today]  -> today, if today's post still needs writing (else empty)
  python postqueue.py status [today]     -> human summary
"""
from __future__ import annotations

import json
import sys

from common import POSTS_DIR, is_off_day, load_history, published_folder, today_pkt


def consumed(history: list[dict]) -> set[str]:
    """Folders already published (a queued post records its folder in "source")."""
    return {published_folder(h) for h in history}


def waiting(today: str, history: list[dict] | None = None) -> list[str]:
    """Unpublished, still-usable post folders, oldest first (extra posts excluded)."""
    history = load_history() if history is None else history
    used = consumed(history)
    out = []
    for f in sorted(POSTS_DIR.glob("*/post.json")):
        slot = f.parent.name
        if slot in used or len(slot) != 10:
            continue
        try:
            p = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        time_sensitive = p.get("category") == "jobs" or p.get("status_verified_today")
        if time_sensitive and slot < today:
            continue  # stale: job openings / "verified today" news are only valid on their own date
        out.append(slot)
    return out


def pick(today: str) -> str:
    """Today's fresh post if it's ready, otherwise the oldest post in the fallback pool (none on off days)."""
    if is_off_day(today):
        return ""
    q = waiting(today)
    if today in q:
        return today
    for slot in q:
        if slot < today:
            return slot
    return ""


def next_date(today: str) -> str:
    """Write today's post unless it's an off day, it exists, or today's slot has already been published."""
    if is_off_day(today):
        return ""
    done = any((h.get("slot") or h.get("date")) == today for h in load_history())
    if done or (POSTS_DIR / today / "post.json").exists():
        return ""
    return today


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    today = sys.argv[2] if len(sys.argv) > 2 else today_pkt()
    if cmd == "pick":
        print(pick(today))
    elif cmd == "next-date":
        print(next_date(today))
    else:
        q = waiting(today)
        print(f"{len(q)} posts in the fallback pool (oldest first): {', '.join(q) or 'none'}")
        print(f"publish today: {'day off' if is_off_day(today) else (pick(today) or 'nothing ready')}")
        print(f"next post to write: {next_date(today) or 'none (written or already published)'}")
