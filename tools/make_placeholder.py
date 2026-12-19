#!/usr/bin/env python3
"""Generate the "image not archived" stand-ins used for photos the Wayback
Machine never saved. Requires Pillow.

Usage: make_placeholder.py <out_dir>   -> missing.png, missing.jpg
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 640, 480
BG = (233, 233, 235)
FG = (120, 120, 126)
SUB = (150, 150, 156)
FONT_DIR = "/System/Library/Fonts/Supplemental/"


def font(name, size):
    try:
        return ImageFont.truetype(FONT_DIR + name, size)
    except OSError:
        return ImageFont.load_default(size)


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)

    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # Border
    d.rectangle([6, 6, W - 7, H - 7], outline=(200, 200, 204), width=2)

    # Picture icon: frame, sun, mountains
    cx, cy = W // 2, 170
    fw, fh = 150, 110
    d.rounded_rectangle(
        [cx - fw // 2, cy - fh // 2, cx + fw // 2, cy + fh // 2],
        radius=10, outline=FG, width=6,
    )
    d.ellipse([cx + 22, cy - 38, cx + 46, cy - 14], outline=FG, width=5)
    d.line(
        [(cx - 60, cy + 40), (cx - 18, cy - 8), (cx + 8, cy + 18),
         (cx + 28, cy + 2), (cx + 60, cy + 40)],
        fill=FG, width=6, joint="curve",
    )

    title = "Photo not archived"
    sub = "The Internet Archive did not save this image."
    ft, fs = font("Georgia Bold.ttf", 40), font("Georgia Italic.ttf", 22)
    tw = d.textlength(title, font=ft)
    sw = d.textlength(sub, font=fs)
    d.text(((W - tw) / 2, 285), title, font=ft, fill=FG)
    d.text(((W - sw) / 2, 345), sub, font=fs, fill=SUB)

    img.save(out / "missing.png", optimize=True)
    img.save(out / "missing.jpg", quality=85, optimize=True, progressive=True)
    for f in ("missing.png", "missing.jpg"):
        print(out / f, (out / f).stat().st_size, "bytes")


if __name__ == "__main__":
    main()
