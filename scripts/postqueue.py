"""Post queue helpers.

Prepared posts are a queue: each day the OLDEST unpublished post is published (so a missed day,
e.g. an expired token, never wastes a finished post), and Claude only writes a new one when fewer
than (days_ahead + 1) posts are waiting.

  python postqueue.py pick [today]       -> folder to publish today (empty if none)
  python postqueue.py next-date [today]  -> date for the next post to write (empty if the queue is full)
  python postqueue.py status [today]     -> human summary
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta

from common import POSTS_DIR, load_config, load_history, published_folder, today_pkt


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
    """Oldest waiting post whose date has come (future-dated posts wait for their day)."""
    for slot in waiting(today):
        if slot <= today:
            return slot
    return ""


def next_date(today: str) -> str:
    ahead = load_config()["schedule"].get("days_ahead", 2)
    q = waiting(today)
    if len(q) >= ahead + 1:
        return ""
    existing = sorted(f.parent.name for f in POSTS_DIR.glob("*/post.json") if len(f.parent.name) == 10)
    d = date.fromisoformat(today)
    if existing:
        d = max(d, date.fromisoformat(existing[-1]) + timedelta(days=1))
    return d.isoformat()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    today = sys.argv[2] if len(sys.argv) > 2 else today_pkt()
    if cmd == "pick":
        print(pick(today))
    elif cmd == "next-date":
        print(next_date(today))
    else:
        q = waiting(today)
        print(f"{len(q)} posts waiting (oldest first): {', '.join(q) or 'none'}")
        print(f"publish today: {pick(today) or 'nothing ready'}")
        print(f"next post to write: {next_date(today) or 'none needed (queue full)'}")
