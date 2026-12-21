"""Рисует скелет OpenPose (18 точек COCO) для сцены прыжка по камням.

Это мой 'набросок позы': точки расставлены руками, цвета и толщина как у
препроцессора OpenPose, поэтому ControlNet понимает картинку без всякой детекции.
"""
import math
import sys

from PIL import Image, ImageDraw

W, H = 768, 512

# правая/левая - со стороны героини. Прыжок вправо: задняя нога вытянута,
# передняя согнута, левая рука с фонарём поднята, правая отведена назад.
POINTS = {
    0: (372, 108),   # нос
    1: (380, 160),   # шея
    2: (340, 166),   # правое плечо
    3: (300, 206),   # правый локоть
    4: (262, 234),   # правая кисть
    5: (420, 158),   # левое плечо
    6: (462, 120),   # левый локоть
    7: (490, 74),    # левая кисть (фонарь)
    8: (360, 286),   # правое бедро
    9: (300, 346),   # правое колено
    10: (232, 394),  # правая стопа
    11: (402, 282),  # левое бедро
    12: (470, 318),  # левое колено
    13: (456, 400),  # левая стопа
    14: (363, 100),  # правый глаз
    15: (382, 99),   # левый глаз
    16: (352, 106),  # правое ухо
    17: (395, 104),  # левое ухо
}

LIMBS = [(1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7), (1, 8), (8, 9), (9, 10),
         (1, 11), (11, 12), (12, 13), (1, 0), (0, 14), (14, 16), (0, 15), (15, 17)]
COLORS = [(255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0), (170, 255, 0),
          (85, 255, 0), (0, 255, 0), (0, 255, 85), (0, 255, 170), (0, 255, 255),
          (0, 170, 255), (0, 85, 255), (0, 0, 255), (85, 0, 255), (170, 0, 255),
          (255, 0, 255), (255, 0, 170), (255, 0, 85)]


def limb_polygon(p, q, width=4):
    (x1, y1), (x2, y2) = p, q
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    length = math.hypot(x2 - x1, y2 - y1) / 2
    ang = math.atan2(y2 - y1, x2 - x1)
    pts = []
    for k in range(36):
        t = 2 * math.pi * k / 36
        ex, ey = length * math.cos(t), width * math.sin(t)
        pts.append((cx + ex * math.cos(ang) - ey * math.sin(ang),
                    cy + ex * math.sin(ang) + ey * math.cos(ang)))
    return pts


def draw(points=POINTS):
    img = Image.new("RGB", (W, H), "black")
    d = ImageDraw.Draw(img)
    for i, (a, b) in enumerate(LIMBS):
        c = tuple(int(v * 0.6) for v in COLORS[i])
        d.polygon(limb_polygon(points[a], points[b]), fill=c)
    for i, (x, y) in points.items():
        d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=COLORS[i])
    return img


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/pose_leap.png"
    draw().save(out)
    print(out)
