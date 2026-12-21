"""Собирает slides.pdf (16:9) из slides.json: заголовок, пункты, картинки."""
import json
import os
import sys
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from PIL import Image  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
if os.path.exists(FONT):
    font_manager.fontManager.addfont(FONT)
    plt.rcParams["font.family"] = font_manager.FontProperties(fname=FONT).get_name()

BG = "#f6f1e7"
INK = "#2b2b2b"


def place_images(fig, imgs, x0, x1, y_top, y_bottom, cols):
    """Раскладывает картинки сеткой в прямоугольнике [x0, x1] x [y_bottom, y_top]."""
    n = len(imgs)
    rows = (n + cols - 1) // cols
    cap_h = 0.035 if any(not isinstance(i, str) for i in imgs) else 0.0
    cw, ch = (x1 - x0) / cols, (y_top - y_bottom) / rows
    for i, item in enumerate(imgs):
        path, cap = (item, None) if isinstance(item, str) else item
        r, c = divmod(i, cols)
        im = Image.open(os.path.join(ROOT, path)).convert("RGB")
        im.thumbnail((1100, 1100))  # pdf не раздувать
        ar = im.width / im.height * (7.5 / 13.33)  # в долях фигуры
        w, h = cw - 0.012, (cw - 0.012) / ar
        if h > ch - cap_h - 0.01:
            h = ch - cap_h - 0.01
            w = h * ar
        left = x0 + c * cw + (cw - w) / 2
        bottom = y_top - r * ch - (ch - h - cap_h) / 2 - h  # по центру своей клетки
        ax = fig.add_axes([left, bottom, w, h])
        ax.imshow(im)
        ax.axis("off")
        if cap:
            fig.text(left + w / 2, bottom - 0.008, cap, fontsize=12, color="#555",
                     ha="center", va="top")


def slide(pdf, s):
    fig = plt.figure(figsize=(13.33, 7.5), facecolor=BG)
    fig.text(0.05, 0.9, s["title"], fontsize=30, color=INK, weight="bold", va="center")
    if s.get("subtitle"):
        fig.text(0.05, 0.83, s["subtitle"], fontsize=17, color="#6b5d4b", va="center")
    imgs, bullets = s.get("images", []), s.get("bullets", [])
    stack = s.get("layout") == "stack" or not imgs or not bullets
    width = (130 if imgs else 118) if stack else 46
    y = 0.76
    for b in bullets:
        txt = textwrap.fill(b, width, initial_indent="- ", subsequent_indent="  ")
        fs = 17 if not (stack and imgs) else 15
        fig.text(0.05, y, txt, fontsize=fs, color=INK, va="top", linespacing=1.3)
        y -= (0.05 if fs == 17 else 0.044) * (txt.count("\n") + 1) + 0.018
    if imgs:
        cols = s.get("cols", len(imgs))
        if stack:
            top = y - 0.01 if bullets else 0.76
            place_images(fig, imgs, 0.05, 0.95, top, 0.09, cols)
        else:
            place_images(fig, imgs, 0.5, 0.95, 0.76, 0.09, cols)
    if s.get("footer"):
        fig.text(0.05, 0.035, s["footer"], fontsize=13, color="#6b5d4b")
    pdf.savefig(fig, facecolor=BG)
    plt.close(fig)


def main(spec, out):
    with open(spec, encoding="utf-8") as f:
        slides = json.load(f)
    with PdfPages(out) as pdf:
        for s in slides:
            slide(pdf, s)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "scripts", "slides.json"),
         sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "slides.pdf"))
