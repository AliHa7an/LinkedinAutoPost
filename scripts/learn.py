"""Turn post performance into short, evidence-based guidance for the content run (data/LEARNINGS.md).

Joins data/performance.json with each published post's metadata (category, layout, theme, animated,
news vs evergreen, length, hook) and reports what is above or below the median. No Claude tokens.

  python learn.py
"""
from __future__ import annotations

import json
import statistics as st
from collections import defaultdict
from datetime import date

from common import DATA_DIR, POSTS_DIR, load_history, published_folder

OUT = DATA_DIR / "LEARNINGS.md"


def rows() -> list[dict]:
    perf = json.loads((DATA_DIR / "performance.json").read_text()).get("posts", {}) \
        if (DATA_DIR / "performance.json").exists() else {}
    out = []
    for h in load_history():
        if not h.get("urn") or h.get("status") not in (None, "posted"):
            continue
        rec = None
        for key in (h.get("slot"), h.get("date"), published_folder(h)):
            if key and key in perf:
                rec = perf[key]; break
        if not rec:
            # posted_at is UTC; LinkedIn dates are local, so also try the PKT day
            from analytics import posted_day
            rec = perf.get(posted_day(h))
        if not rec or not rec.get("impressions"):
            continue
        p = {}
        f = POSTS_DIR / published_folder(h) / "post.json"
        if f.exists():
            p = json.loads(f.read_text())
        img = p.get("image", {})
        eng = rec.get("engagements")
        if eng is None and "reaction" in rec:
            eng = sum(rec.get(k, 0) for k in ("reaction", "comment", "reshare"))
        text = p.get("text", "")
        out.append({
            "day": h.get("slot") or h["date"], "impressions": rec["impressions"], "eng": eng,
            "rate": eng / rec["impressions"] if eng is not None and rec["impressions"] else None,
            "comments": rec.get("comment"), "category": h.get("category") or p.get("category"),
            "theme": h.get("theme") or p.get("theme"), "layout": img.get("visual_type", "?"),
            "motion": "animated" if img.get("animated") else "still",
            "kind": "news" if p.get("news") else "evergreen",
            "length": "short (<=300)" if len(text) <= 300 else ("medium (301-800)" if len(text) <= 800 else "long (800+)"),
            "hook": text.split("\n")[0][:90], "topic": h.get("topic", "")[:70]})
    return out


def group(data: list[dict], key: str, med_imp: float) -> list[str]:
    g = defaultdict(list)
    for r in data:
        g[r[key]].append(r)
    lines = []
    for k, rs in sorted(g.items(), key=lambda kv: -st.median(x["impressions"] for x in kv[1])):
        mi = st.median(x["impressions"] for x in rs)
        rates = [x["rate"] for x in rs if x["rate"] is not None]
        mr = st.median(rates) * 100 if rates else None
        tag = "above" if mi > med_imp * 1.15 else ("below" if mi < med_imp * 0.85 else "around")
        weak = " (weak signal, n<3)" if len(rs) < 3 else ""
        er = f"{mr:.1f}% engagement" if mr is not None else "engagement n/a"
        lines.append(f"  - {k}: {mi:,.0f} impressions, {er}, n={len(rs)}: {tag} median{weak}")
    return lines


def main() -> None:
    data = rows()
    if len(data) < 5:
        OUT.write_text("# What works for this audience\n\n"
                       f"Not enough performance data yet ({len(data)} posts with numbers; need 5+). "
                       "Follow the brief.\n")
        print(f"{len(data)} posts with data: not enough yet"); return
    med_imp = st.median(r["impressions"] for r in data)
    med_rate = st.median([r["rate"] for r in data if r["rate"] is not None] or [0]) * 100
    best = sorted(data, key=lambda r: (r["impressions"] * (1 + 10 * (r["rate"] or 0))), reverse=True)
    fmt = lambda r: f"{r['rate']*100:.1f}%" if r["rate"] is not None else "n/a"
    L = [f"# What works for this audience (auto-updated {date.today()}, {len(data)} posts with numbers)", "",
         f"Median: {med_imp:,.0f} impressions, {med_rate:.1f}% engagement. Lean towards what's above median; "
         "don't copy a topic, copy the pattern (hook style, angle, layout). Weak signals are hints, not rules.", "",
         "Best posts (impressions | engagement | layout | hook):"]
    L += [f"  - {r['impressions']:,} | {fmt(r)} | {r['layout']} | {r['hook']}" for r in best[:5]]
    L += ["", "Weakest posts (avoid these patterns):"]
    L += [f"  - {r['impressions']:,} | {fmt(r)} | {r['layout']} | {r['hook']}" for r in best[-3:]]
    for key, title in (("kind", "News vs evergreen"), ("length", "Text length"), ("motion", "Animated vs still"),
                       ("layout", "Layout"), ("category", "Category"), ("theme", "Theme")):
        L += ["", f"{title}:"] + group(data, key, med_imp)[:8]
    OUT.write_text("\n".join(L) + "\n")
    print(f"{len(data)} posts with data -> {OUT.relative_to(DATA_DIR.parent)}")


if __name__ == "__main__":
    main()
