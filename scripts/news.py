"""What's new in tech: a short digest of official announcements from the last N days.

Reads the official RSS/Atom feeds listed in config.json > news.feeds (model labs, frameworks, platforms),
keeps items from the last news.max_age_days days, drops items too similar to earlier posts, and prints
a compact list for the content run. No Claude tokens are spent here; a feed that fails is skipped.

  python news.py [date]
"""
from __future__ import annotations

import concurrent.futures as cf
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from common import POSTS_DIR, load_config, load_history, similarity, today_pkt

UA = "Mozilla/5.0 (LinkedinAutoPost news digest; +https://github.com/AliHa7an/LinkedinAutoPost)"


def _text(el, *names):
    for n in names:
        for child in el:
            if child.tag.split("}")[-1] == n:
                if n == "link" and child.get("href"):
                    return child.get("href")
                if child.text and child.text.strip():
                    return child.text.strip()
    return ""


def _when(s: str):
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
    except Exception:
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return None
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).date()


def fetch(source: str, url: str) -> list[dict]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        root = ET.fromstring(urllib.request.urlopen(req, timeout=15).read())
    except Exception as e:
        print(f"  (skipped {source}: {type(e).__name__})", file=sys.stderr)
        return []
    items = [el for el in root.iter() if el.tag.split("}")[-1] in ("item", "entry")]
    out = []
    for el in items[:40]:
        out.append({"source": source, "title": " ".join(_text(el, "title").split()),
                    "url": _text(el, "link"),
                    "date": _when(_text(el, "pubDate", "published", "updated", "date"))})
    return out


def digest(day: str, limit: int = 20) -> list[dict]:
    cfg = load_config().get("news", {})
    max_age = cfg.get("max_age_days", 14)
    d = date.fromisoformat(day[:10])
    with cf.ThreadPoolExecutor(8) as ex:
        results = ex.map(lambda f: fetch(f["source"], f["url"]), cfg.get("feeds", []))
    items = [i for r in results for i in r if i["date"] and d - timedelta(days=max_age) <= i["date"] <= d]
    past = [h.get("topic", "") for h in load_history()]
    past += [__import__("json").loads(p.read_text()).get("topic", "") for p in POSTS_DIR.glob("*/post.json")]
    fresh = [i for i in items if i["title"] and max((similarity(i["title"], t) for t in past), default=0) < 0.35]
    skip = cfg.get("skip_words", [])
    fresh = [i for i in fresh if not any(w in (i["title"] + " " + i["url"]).lower() for w in skip)]
    fresh.sort(key=lambda i: i["date"], reverse=True)
    per, out = {}, []
    for i in fresh:  # a few per source, so one busy blog can't crowd out the rest
        if per.get(i["source"], 0) < cfg.get("max_per_source", 4):
            per[i["source"]] = per.get(i["source"], 0) + 1
            out.append(i)
    return out[:limit]


if __name__ == "__main__":
    day = sys.argv[1] if len(sys.argv) > 1 else today_pkt()
    items = digest(day)
    print(f"Official announcements, last {load_config().get('news', {}).get('max_age_days', 14)} days "
          f"(newest first; already-covered ones removed):")
    for i in items:
        print(f"- {i['date'].isoformat()[5:]} {i['source']}: {i['title'][:90]} | {i['url']}")
    if not items:
        print("- (no feed items found: use WebSearch on the official sites named in the brief)")
