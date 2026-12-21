"""Сетки картинок с подписями для experiments/ и README."""
from PIL import Image, ImageDraw, ImageFont

FONT = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"


def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default()


def make_grid(paths, labels, cols, out, tile_w=384, title=None, quality=85):
    ims = [Image.open(p).convert("RGB") for p in paths]
    tile_h = round(tile_w * ims[0].height / ims[0].width)
    lab_h = 30
    top = 44 if title else 0
    rows = (len(ims) + cols - 1) // cols
    W = cols * tile_w + (cols + 1) * 6
    H = top + rows * (tile_h + lab_h) + (rows + 1) * 6
    g = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(g)
    if title:
        d.text((10, 8), title, fill="black", font=font(24))
    f = font(19)
    for i, (im, lab) in enumerate(zip(ims, labels)):
        r, c = divmod(i, cols)
        x = 6 + c * (tile_w + 6)
        y = top + 6 + r * (tile_h + lab_h + 6)
        g.paste(im.resize((tile_w, tile_h), Image.LANCZOS), (x, y))
        d.text((x + 4, y + tile_h + 4), lab, fill="black", font=f)
    g.save(out, quality=quality, optimize=True)
    return out


def save_jpg(src, out, max_w=None, quality=88):
    im = Image.open(src).convert("RGB")
    if max_w and im.width > max_w:
        im = im.resize((max_w, round(max_w * im.height / im.width)), Image.LANCZOS)
    im.save(out, quality=quality, optimize=True)
    return out
