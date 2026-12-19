"""One-shot check for a just-written post: validate (new-post rules) + render + one preview to look at.

  python check.py <date>      exit 1 with the problems listed, or print the preview path
"""
import sys
from pathlib import Path

from common import validate_post
from render import LayoutError, render

day = sys.argv[1]
problems = validate_post(day, new=True)
if problems:
    print("FAILED:\n  - " + "\n  - ".join(problems)); sys.exit(1)
try:
    out = render(day)
except LayoutError as e:
    print(f"FAILED: {e}"); sys.exit(1)

from PIL import Image
img = Image.open(out)
n = getattr(img, "n_frames", 1)
img.seek(min(n - 1, round(n * 0.85)) if n > 1 else 0)  # animated: the fully revealed frame
frame = img.convert("RGB")
frame = frame.resize((640, round(frame.height * 640 / frame.width)))
Path("/tmp/work").mkdir(exist_ok=True)
frame.save("/tmp/work/look.png")
print("OK. Look at /tmp/work/look.png")
