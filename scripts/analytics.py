"""Collect performance numbers for published posts into data/performance.json.

Two sources, both official (no scraping, no browser automation):
  1. LinkedIn API memberCreatorPostAnalytics (needs the r_member_postAnalytics permission; token in
     LINKEDIN_ANALYTICS_TOKEN, or LINKEDIN_ACCESS_TOKEN if that token has the permission).
  2. LinkedIn's own analytics export: Analytics > Content > Export (.xlsx), dropped into data/analytics/.
     Its TOP POSTS sheet lists post URL, publish date, engagements and impressions.

  python analytics.py
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from common import DATA_DIR, load_config, load_history, published_folder

PERF = DATA_DIR / "performance.json"
EXPORTS = DATA_DIR / "analytics"
PKT = timezone(timedelta(hours=5))
METRICS = ["IMPRESSION", "MEMBERS_REACHED", "REACTION", "COMMENT", "RESHARE"]


def load_perf() -> dict:
    return json.loads(PERF.read_text()) if PERF.exists() else {"posts": {}, "api": "not tried"}


def posted_day(h: dict) -> str:
    try:
        return datetime.fromisoformat(h["posted_at"]).astimezone(PKT).date().isoformat()
    except Exception:
        return h.get("slot") or h["date"]


def from_api(perf: dict, history: list[dict]) -> None:
    import requests
    token = os.environ.get("LINKEDIN_ANALYTICS_TOKEN") or os.environ.get("LINKEDIN_ACCESS_TOKEN")
    if not token:
        perf["api"] = "no token"; return
    version = load_config().get("linkedin", {}).get("api_version", "202603")
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {token}", "LinkedIn-Version": str(version),
                      "X-Restli-Protocol-Version": "2.0.0"})
    today = date.today()
    for h in history:
        urn = h.get("urn")
        if h.get("status") not in (None, "posted") or not urn:
            continue
        age = (today - date.fromisoformat(posted_day(h))).days
        rec = perf["posts"].get(posted_day(h), {})
        # Numbers settle after about a week: refresh daily for 14 days, then weekly up to 60 days.
        if age < 1 or age > 60 or (age > 14 and rec.get("fetched_on") and
                                   (today - date.fromisoformat(rec["fetched_on"])).days < 7):
            continue
        kind = "ugc" if ":ugcPost:" in urn else "share"
        ent = f"({kind}:{urllib.parse.quote(urn, safe='')})"
        vals = {}
        for m in METRICS:
            r = s.get(f"https://api.linkedin.com/rest/memberCreatorPostAnalytics?q=entity&entity={ent}"
                      f"&queryType={m}&aggregation=TOTAL", timeout=20)
            if r.status_code in (401, 403):
                perf["api"] = f"no permission (HTTP {r.status_code}): needs r_member_postAnalytics"
                return
            if r.ok:
                els = r.json().get("elements") or []
                vals[m.lower()] = sum(int(e.get("count", 0)) for e in els)
        if vals:
            rec.update(vals, source="api", fetched_on=today.isoformat(), urn=urn)
            perf["posts"][posted_day(h)] = rec
    perf["api"] = "ok"


def from_exports(perf: dict) -> int:
    """Read every .xlsx export in data/analytics/ (newest last, so newer numbers win)."""
    try:
        import openpyxl
    except ImportError:
        return 0
    n = 0
    by_id = {}
    for h in load_history():
        m = re.search(r"(\d{15,})", h.get("urn", ""))
        if m:
            by_id[m.group(1)] = h.get("slot") or h["date"]
    for f in sorted(EXPORTS.glob("*.xlsx"), key=lambda p: p.stat().st_mtime):
        wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
        for ws in wb.worksheets:
            rows = list(ws.iter_rows(values_only=True))
            for i, row in enumerate(rows):
                cols = [j for j, v in enumerate(row) if isinstance(v, str) and v.strip().lower() == "post url"]
                for c in cols:
                    metric = str(row[c + 2] if c + 2 < len(row) else "").strip().lower()
                    if metric not in ("engagements", "impressions"):
                        continue
                    for r in rows[i + 1:]:
                        url, when, val = (r[c] if c < len(r) else None, r[c + 1] if c + 1 < len(r) else None,
                                          r[c + 2] if c + 2 < len(r) else None)
                        if not (isinstance(url, str) and "linkedin.com" in url and val is not None):
                            continue
                        d = when.date() if isinstance(when, datetime) else None
                        if d is None and isinstance(when, str):
                            for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%d/%m/%Y"):
                                try:
                                    d = datetime.strptime(when.strip(), fmt).date(); break
                                except ValueError:
                                    pass
                        if not d:
                            continue
                        # Match the post by its share ID (in the URL) to the day it was published by us
                        key = d.isoformat()
                        m = re.search(r"(?:share|activity|ugcPost)[-:](\d{15,})", url)
                        if m and m.group(1) in by_id:
                            key = by_id[m.group(1)]
                        rec = perf["posts"].setdefault(key, {})
                        if rec.get("source") != "api":
                            rec[metric] = int(str(val).replace(',', '')); rec["source"] = "export"; rec["export_url"] = url
                            rec["fetched_on"] = date.today().isoformat(); n += 1
    return n


if __name__ == "__main__":
    perf = load_perf()
    history = load_history()
    from_api(perf, history)
    got = from_exports(perf)
    PERF.write_text(json.dumps(perf, indent=1, sort_keys=True) + "\n")
    print(f"API: {perf['api']}; export rows read: {got}; posts with numbers: {len(perf['posts'])}")
