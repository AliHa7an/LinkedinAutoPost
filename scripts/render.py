"""Render posts/<date>/image.html to image.png (or image.gif when animated).

Usage: python scripts/render.py 2026-09-28
"""
from __future__ import annotations

import io
import sys

from PIL import Image
from playwright.sync_api import sync_playwright

from common import load_config, load_post, post_dir

# Syntax colours for <pre> code, added at render time (no tokens spent): comments, strings, keywords,
# numbers, function calls and YAML/JSON keys get the theme's syntax colours from brand.css.
HIGHLIGHT_JS = r"""
() => {
  const re = /(\/\/[^\n]*|\/\*[\s\S]*?\*\/|(?:^|(?<=\s))#[^\n{]*$|--\s[^\n]*$)|("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)|(^[ \t-]*[A-Za-z_][\w-]*(?=:(?:\s|$)))|\b(const|let|var|function|return|await|async|if|else|for|of|in|new|import|from|export|default|class|extends|implements|interface|type|enum|throw|try|catch|finally|true|false|null|undefined|this|typeof|instanceof|keyof|satisfies|as|def|yield|with|while|switch|case|break|continue|public|private|readonly|static|void|None|True|False|SELECT|FROM|WHERE|INSERT|INTO|VALUES|UPDATE|SET|DELETE|JOIN|ON|AND|OR|NOT)\b|\b(\d[\d_.]*(?:n|ms|px)?)\b|([A-Za-z_$][\w$]*)(?=\()/gm;
  const esc = (t) => t.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const cls = [null, 'tk-c', 'tk-s', 'tk-p', 'tk-k', 'tk-n', 'tk-f'];
  for (const pre of document.querySelectorAll('pre')) {
    if (pre.children.length || pre.dataset.plain !== undefined) continue;
    const src = pre.textContent; let out = '', last = 0;
    for (const m of src.matchAll(re)) {
      const g = m.findIndex((v, i) => i > 0 && v !== undefined);
      if (g < 1 || !m[0]) continue;
      out += esc(src.slice(last, m.index)) + '<span class="' + cls[g] + '">' + esc(m[0]) + '</span>';
      last = m.index + m[0].length;
    }
    pre.innerHTML = out + esc(src.slice(last));
  }
}
"""

# Pause every CSS/Web animation and SVG SMIL clock, then jump all of them to time t (ms).
SEEK_JS = """
(t) => {
  for (const a of document.getAnimations()) { a.pause(); a.currentTime = t; }
  for (const s of document.querySelectorAll('svg')) {
    if (s.pauseAnimations) { s.pauseAnimations(); s.setCurrentTime(t / 1000); }
  }
}
"""


def seek_all(page, t_ms: float) -> None:
    page.evaluate(SEEK_JS, t_ms)


# Finds text that overlaps other text or spills outside the canvas.
LAYOUT_JS = """
() => {
  const W = innerWidth, H = innerHeight, boxes = [], problems = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const n = walker.currentNode, el = n.parentElement;
    if (!n.textContent.trim() || !el) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.display === 'none' || parseFloat(cs.opacity) < 0.05) continue;
    const r = document.createRange(); r.selectNodeContents(n);
    for (const b of r.getClientRects()) {
      if (b.width < 2 || b.height < 2) continue;
      boxes.push({t: n.textContent.trim().slice(0, 40), el, l: b.left, r: b.right, top: b.top, bot: b.bottom});
    }
  }
  const filled = (cs) => (cs.backgroundColor !== 'rgba(0, 0, 0, 0)' && cs.backgroundColor !== 'transparent') ||
    cs.backgroundImage !== 'none';
  const bw = (cs, side) => parseFloat(cs['border' + side + 'Width']) > 0 && cs['border' + side + 'Style'] !== 'none';
  const GAP = 6;  // text must keep at least this many px inside any visible box edge around it
  for (const b of boxes) {
    if (b.l < 0 || b.top < 0 || b.r > W + 1 || b.bot > H + 1) problems.push(`text off canvas: "${b.t}"`);
    for (let a = b.el; a && a !== document.body && a !== document.documentElement; a = a.parentElement) {
      const cs = getComputedStyle(a);
      if (cs.display.startsWith('inline') && cs.display !== 'inline-block' || a.tagName === 'CODE') continue;  // inline chips sit tight by design
      const r = a.getBoundingClientRect();
      if (r.width >= W - 2 && r.height >= H - 2) continue;  // full-canvas backgrounds
      const f = filled(cs);
      const hit = ((f || bw(cs, 'Bottom')) && b.bot > r.bottom - GAP) ||
                  ((f || bw(cs, 'Top')) && b.top < r.top + GAP - 2) ||
                  ((f || bw(cs, 'Right')) && b.r > r.right - GAP) ||
                  ((f || bw(cs, 'Left')) && b.l < r.left + GAP - 2);
      if (hit) { problems.push(`text touches or leaves the edge of its box: "${b.t}"`); break; }
    }
  }
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
    const a = boxes[i], b = boxes[j];
    if (a.el === b.el || a.el.contains(b.el) || b.el.contains(a.el)) continue;
    const ox = Math.min(a.r, b.r) - Math.max(a.l, b.l), oy = Math.min(a.bot, b.bot) - Math.max(a.top, b.top);
    if (ox > 4 && oy > 4) problems.push(`text overlaps: "${a.t}" / "${b.t}"`);
  }
  return [...new Set(problems)];
}
"""


def check_layout(page) -> list[str]:
    return page.evaluate(LAYOUT_JS)


class LayoutError(Exception):
    pass


def render(day: str) -> str:
    cfg = load_config()["image"]
    post = load_post(day)
    img = post["image"]
    folder = post_dir(day)
    html = (folder / img.get("file", "image.html")).resolve()
    animated = bool(img.get("animated"))

    w, h = (cfg["gif_width"], cfg["gif_height"]) if animated else (cfg["width"], cfg["height"])
    with sync_playwright() as p:
        browser = p.chromium.launch()
        # Still images at 2x (2160x2700) for crisp text on high-DPI phones; GIFs stay 1x (LinkedIn pixel limit).
        page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1 if animated else 2)
        page.goto(html.as_uri(), wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.evaluate(HIGHLIGHT_JS)
        page.wait_for_timeout(400)

        if not animated:
            problems = check_layout(page)
            if problems:
                # Content a little too tall for the v2 type scale: retry once with the compact scale.
                page.evaluate("document.body.classList.add('compact')")
                page.wait_for_timeout(200)
                problems = check_layout(page)
            if problems:
                browser.close()
                raise LayoutError("image layout problems:\n  - " + "\n  - ".join(problems))
            out = folder / "image.png"
            page.screenshot(path=str(out), full_page=False)
            browser.close()
            return str(out)

        duration = int(img.get("duration_ms", 4000))
        n = int(img.get("frames", cfg["gif_frames"]))
        if n > cfg["gif_max_frames"] or n * w * h >= cfg["gif_max_total_pixels"]:
            browser.close()
            raise LayoutError(f"GIF too large for LinkedIn: {n} frames x {w}x{h}; reduce frames")
        frames, problems = [], set()
        for i in range(n):
            seek_all(page, duration * i / n)
            page.wait_for_timeout(30)
            if i % 4 == 0:
                problems.update(check_layout(page))
            frames.append(Image.open(io.BytesIO(page.screenshot())).convert("RGB"))
        browser.close()
        if problems:
            raise LayoutError("image layout problems:\n  - " + "\n  - ".join(sorted(problems)))

    # Start the loop on the fully revealed frame (~85% of the loop): feeds and previews often show the
    # first frame before playing, and a half-empty first frame looks broken.
    start = min(len(frames) - 1, round(len(frames) * 0.85))
    frames = frames[start:] + frames[:start]

    out = folder / "image.gif"
    colors = 256
    while True:
        # One shared palette for all frames: smaller file and no colour flicker.
        # Palette from frames across the whole loop, so colours that appear later stay exact.
        sample = frames[::max(1, len(frames) // 8)]
        fw, fh = frames[0].size
        montage = Image.new("RGB", (fw, fh * len(sample)))
        for k, f in enumerate(sample):
            montage.paste(f, (0, fh * k))
        base = montage.quantize(colors=colors, method=Image.Quantize.MEDIANCUT)
        pal = [f.quantize(palette=base, dither=Image.Dither.NONE) for f in frames]
        buf = io.BytesIO()
        pal[0].save(buf, format="GIF", save_all=True, append_images=pal[1:],
                    duration=max(40, duration // n), loop=0, optimize=True, disposal=1)
        if buf.tell() <= cfg["gif_max_bytes"] or colors <= 32:
            break
        colors //= 2
    out.write_bytes(buf.getvalue())
    return str(out)


def write_previews(image_path: str, out_dir: str) -> list[str]:
    """Save PNG previews (3 frames for a GIF) so a reviewer can look at them."""
    from pathlib import Path
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    img = Image.open(image_path)
    n = getattr(img, "n_frames", 1)
    # Start, middle, and the fully revealed state (~85% of the loop, before the reset), so a
    # reviewer always sees every element at full strength.
    picks = sorted({0, n // 3, (2 * n) // 3}) if n > 1 else [0]  # frame 0 = fully revealed
    paths = []
    for i in picks:
        img.seek(i)
        f = out / f"preview-frame{i:02d}.png"
        frame = img.convert("RGB")
        if frame.width > 800:  # previews are for checking layout; small = fewer tokens to look at
            frame = frame.resize((800, round(frame.height * 800 / frame.width)))
        frame.save(f)
        paths.append(str(f))
    return paths


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("date")
    ap.add_argument("--preview", help="also write PNG previews to this folder")
    a = ap.parse_args()
    result = render(a.date)
    print(result)
    if a.preview:
        for f in write_previews(result, a.preview):
            print("preview:", f)
