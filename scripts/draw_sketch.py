"""Грубый цветовой набросок композиции 'внутри заброшенного маяка' для img2img.

Пятна цвета и линии, никаких деталей: снизу маленькая жёлтая фигурка с синим огоньком,
вверх уходит винтовая лестница, сбоку тёплый свет из узких окон.
"""
import math
import sys

from PIL import Image, ImageDraw, ImageFilter

W, H = 768, 512


def draw():
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):  # стены: сверху темнее
        k = y / H
        d.line([(0, y), (W, y)], fill=(int(30 + 40 * k), int(40 + 40 * k), int(52 + 30 * k)))
    # светлое отверстие наверху башни
    d.ellipse((300, -60, 468, 40), fill=(170, 175, 160))
    # окна-бойницы и лучи света
    light = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(light)
    for x0, y0 in [(90, 150), (650, 110), (130, 330)]:
        ld.polygon([(x0, y0), (x0 + 18, y0), (x0 + 220 if x0 < 384 else x0 - 200, y0 + 260),
                    (x0 + 140 if x0 < 384 else x0 - 260, y0 + 260)], fill=(240, 180, 110, 60))
        d.rectangle((x0, y0, x0 + 18, y0 + 60), fill=(235, 170, 95))
    img.paste(light, (0, 0), light)
    d = ImageDraw.Draw(img)
    # винтовая лестница: спираль, сужается кверху
    pts = []
    for k in range(721):
        th = k / 720 * 8 * math.pi
        t = k / 720
        rx, ry, cy = 330 - t * 200, 60 - t * 40, 440 - t * 400
        pts.append((384 + rx * math.cos(th), cy + ry * math.sin(th), t))
    for (x1, y1, t), (x2, y2, _) in zip(pts, pts[1:]):
        d.line([(x1, y1), (x2, y2)], fill=(125, 92, 62), width=int(14 - t * 9))
    # пол
    d.ellipse((120, 440, 648, 540), fill=(55, 50, 48))
    # героиня: жёлтый плащ, шарф, чёрные волосы, синий огонёк
    d.polygon([(372, 468), (396, 468), (404, 420), (364, 420)], fill=(225, 180, 45))
    d.rectangle((366, 416, 402, 424), fill=(190, 40, 40))
    d.ellipse((374, 398, 394, 418), fill=(20, 20, 24))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((396, 410, 436, 450), fill=(90, 150, 255, 150))
    glow = glow.filter(ImageFilter.GaussianBlur(8))
    img.paste(glow, (0, 0), glow)
    ImageDraw.Draw(img).ellipse((410, 424, 420, 436), fill=(150, 200, 255))
    return img.filter(ImageFilter.GaussianBlur(1.2))


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/sketch_tower.png"
    draw().save(out)
    print(out)
