"""Цветовой набросок для финального кадра: ночь, лицо, синий свет снизу.

Нужен только ради палитры: при denoise 0.8 от наброска остаются крупные пятна цвета,
а детали рисует модель. Без него IP-Adapter тянет серый фон референса и ночи нет.
"""
import sys

from PIL import Image, ImageDraw, ImageFilter

W, H = 768, 512


def draw():
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        k = y / H
        d.line([(0, y), (W, y)], fill=(int(14 + 14 * k), int(22 + 16 * k), int(44 + 22 * k)))
    # далёкий маяк с огнём слева
    d.rectangle((118, 150, 136, 300), fill=(60, 66, 84))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((92, 110, 162, 180), fill=(255, 225, 150, 170))
    glow = glow.filter(ImageFilter.GaussianBlur(22))
    img.paste(glow, (0, 0), glow)
    d = ImageDraw.Draw(img)
    # плащ, шарф, волосы, лицо в синем свете
    d.polygon([(250, 512), (300, 330), (480, 330), (540, 512)], fill=(150, 125, 45))
    d.rectangle((320, 290, 460, 340), fill=(130, 30, 34))
    d.ellipse((300, 50, 480, 270), fill=(14, 14, 20))
    d.ellipse((335, 105, 445, 260), fill=(150, 170, 200))
    d.rectangle((300, 105, 480, 135), fill=(14, 14, 20))  # чёлка
    blue = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(blue).ellipse((300, 360, 530, 580), fill=(80, 150, 255, 140))  # свет снизу
    blue = blue.filter(ImageFilter.GaussianBlur(30))
    img.paste(blue, (0, 0), blue)
    d = ImageDraw.Draw(img)
    d.ellipse((392, 430, 432, 478), fill=(160, 210, 255))  # огонёк
    return img.filter(ImageFilter.GaussianBlur(2))


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "assets/sketch_night.png"
    draw().save(out)
    print(out)
