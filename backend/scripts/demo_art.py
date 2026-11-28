"""Original demo illustrations drawn with Pillow (no downloaded images, no third-party rights).

Each style returns JPEG bytes. Sizes differ on purpose (square, tall) so the site's masonry grid
shows varied card heights. Drawing is seeded, so the same style always gives the same picture.
"""

import io
import math
import random
from collections.abc import Callable

from PIL import Image, ImageDraw, ImageFilter

Colour = tuple[int, int, int]
INK: Colour = (28, 24, 34)
CREAM: Colour = (236, 223, 196)


def _blend(a: Colour, b: Colour, t: float) -> Colour:
    return (
        int(a[0] + (b[0] - a[0]) * t),
        int(a[1] + (b[1] - a[1]) * t),
        int(a[2] + (b[2] - a[2]) * t),
    )


def _vertical(size: tuple[int, int], top: Colour, bottom: Colour) -> Image.Image:
    width, height = size
    image = Image.new("RGB", size)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        draw.line([(0, y), (width, y)], fill=_blend(top, bottom, y / max(1, height - 1)))
    return image


def _jpeg(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=86)
    return out.getvalue()


def stained_glass() -> bytes:
    size = (800, 1000)
    rng = random.Random(7)  # noqa: S311 (a picture pattern, not a secret)
    image = Image.new("RGB", size, INK)
    draw = ImageDraw.Draw(image)
    palette = [
        (214, 48, 49),
        (9, 132, 227),
        (253, 203, 110),
        (0, 184, 148),
        (108, 92, 231),
        (225, 112, 85),
        (116, 185, 255),
    ]
    step = 100
    for y in range(0, size[1], step):
        for x in range(0, size[0], step):
            jx, jy = rng.randint(-25, 25), rng.randint(-25, 25)
            centre = (x + step // 2 + jx, y + step // 2 + jy)
            points = [(x, y), (x + step, y), centre]
            draw.polygon(points, fill=rng.choice(palette), outline=INK, width=6)
            points = [(x + step, y), (x + step, y + step), centre]
            draw.polygon(points, fill=rng.choice(palette), outline=INK, width=6)
            points = [(x + step, y + step), (x, y + step), centre]
            draw.polygon(points, fill=rng.choice(palette), outline=INK, width=6)
            points = [(x, y + step), (x, y), centre]
            draw.polygon(points, fill=rng.choice(palette), outline=INK, width=6)
    # A cross of light in the middle and the arched window frame.
    draw.rectangle([370, 180, 430, 820], fill=(255, 244, 214), outline=INK, width=8)
    draw.rectangle([230, 340, 570, 400], fill=(255, 244, 214), outline=INK, width=8)
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([40, 40, 760, 960], radius=360, fill=255)
    frame = Image.new("RGB", size, (60, 40, 70))
    return _jpeg(Image.composite(image, frame, mask))


def sunrise_cross() -> bytes:
    size = (800, 800)
    image = _vertical(size, (255, 140, 90), (142, 77, 255))
    draw = ImageDraw.Draw(image)
    draw.ellipse([250, 330, 550, 630], fill=(255, 214, 120))
    glow = image.filter(ImageFilter.GaussianBlur(30))
    image = Image.blend(image, glow, 0.4)
    draw = ImageDraw.Draw(image)
    draw.polygon(
        [(0, 640), (220, 560), (420, 610), (620, 540), (800, 600), (800, 800), (0, 800)],
        fill=(70, 35, 90),
    )
    draw.rectangle([388, 300, 412, 600], fill=INK)
    draw.rectangle([330, 360, 470, 382], fill=INK)
    return _jpeg(image)


def night_star() -> bytes:
    size = (800, 1000)
    rng = random.Random(3)  # noqa: S311 (a picture pattern, not a secret)
    image = _vertical(size, (12, 18, 54), (60, 40, 110))
    draw = ImageDraw.Draw(image)
    for _ in range(160):
        x, y, r = rng.randint(0, 800), rng.randint(0, 700), rng.choice([1, 1, 2, 3])
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(255, 250, 230))
    cx, cy = 520, 250
    for i in range(16):
        angle = i * math.pi / 8
        length = 260 if i % 2 == 0 else 120
        draw.line(
            [(cx, cy), (cx + length * math.cos(angle), cy + length * math.sin(angle))],
            fill=(255, 236, 170),
            width=4,
        )
    draw.ellipse([cx - 28, cy - 28, cx + 28, cy + 28], fill=(255, 250, 220))
    # Hills and a small stable.
    draw.polygon([(0, 820), (300, 760), (800, 840), (800, 1000), (0, 1000)], fill=(20, 16, 40))
    draw.polygon([(250, 820), (360, 730), (470, 820)], fill=(20, 16, 40))
    draw.rectangle([270, 820, 450, 900], fill=(20, 16, 40))
    draw.rectangle([340, 840, 380, 900], fill=(255, 200, 110))
    return _jpeg(image)


def dove() -> bytes:
    size = (800, 800)
    image = _vertical(size, (196, 230, 255), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    draw.ellipse([260, 330, 560, 470], fill="white", outline=(120, 140, 170), width=5)
    draw.ellipse([510, 300, 600, 380], fill="white", outline=(120, 140, 170), width=5)
    draw.polygon([(598, 335), (650, 345), (598, 355)], fill=(255, 170, 60))
    draw.ellipse([555, 322, 567, 334], fill=INK)
    draw.polygon(
        [(330, 360), (180, 160), (300, 190), (420, 350)],
        fill="white",
        outline=(120, 140, 170),
        width=5,
    )
    draw.polygon(
        [(380, 370), (330, 120), (450, 170), (470, 360)],
        fill="white",
        outline=(120, 140, 170),
        width=5,
    )
    draw.polygon(
        [(270, 400), (150, 470), (200, 480), (280, 440)],
        fill="white",
        outline=(120, 140, 170),
        width=5,
    )
    draw.line([(640, 350), (720, 420)], fill=(60, 120, 60), width=6)
    for i in range(5):
        x, y = 650 + i * 15, 360 + i * 13
        draw.ellipse([x - 12, y - 6, x + 12, y + 6], fill=(90, 160, 80))
    return _jpeg(image)


def candle() -> bytes:
    size = (800, 1000)
    image = _vertical(size, (30, 20, 40), (70, 40, 60))
    glow = Image.new("RGB", size, (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([250, 150, 550, 450], fill=(255, 170, 60))
    image = Image.blend(image, glow.filter(ImageFilter.GaussianBlur(70)), 0.45)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle([340, 400, 460, 900], radius=20, fill=CREAM)
    draw.line([(400, 400), (400, 360)], fill=INK, width=5)
    draw.ellipse([370, 250, 430, 370], fill=(255, 200, 80))
    draw.ellipse([385, 300, 415, 365], fill=(255, 245, 210))
    draw.rounded_rectangle([280, 890, 520, 930], radius=12, fill=(150, 110, 70))
    return _jpeg(image)


def notes() -> bytes:
    size = (800, 800)
    image = _vertical(size, (255, 90, 95), (142, 77, 255))
    draw = ImageDraw.Draw(image)
    for row in range(5):
        y = 300 + row * 40
        draw.line([(60, y), (740, y)], fill=CREAM, width=4)
    positions = [(170, 400, 330), (300, 340, 270), (430, 380, 310), (560, 300, 230)]
    for x, head_y, top in positions:
        draw.ellipse([x - 30, head_y - 20, x + 30, head_y + 20], fill=CREAM)
        draw.line([(x + 27, head_y), (x + 27, top - 80)], fill=CREAM, width=7)
    draw.line([(587, 220), (457, 260)], fill=CREAM, width=14)
    return _jpeg(image)


def galilee_boat() -> bytes:
    size = (800, 1000)
    image = _vertical(size, (255, 200, 140), (110, 170, 230))
    draw = ImageDraw.Draw(image)
    draw.ellipse([520, 140, 660, 280], fill=(255, 236, 170))
    for i in range(10):
        y = 560 + i * 45
        colour = _blend((60, 130, 200), (20, 60, 120), i / 9)
        for x in range(0, 800, 80):
            draw.arc([x - 10, y - 20, x + 90, y + 30], 200, 340, fill=colour, width=8)
        draw.rectangle([0, y + 5, 800, y + 45], fill=colour)
    draw.polygon([(250, 560), (550, 560), (500, 620), (300, 620)], fill=(110, 70, 40))
    draw.line([(400, 560), (400, 330)], fill=(80, 50, 30), width=8)
    draw.polygon([(405, 340), (520, 540), (405, 540)], fill=CREAM)
    return _jpeg(image)


def cartoon_parking() -> bytes:
    size = (800, 800)
    image = _vertical(size, (170, 220, 255), (230, 245, 255))
    draw = ImageDraw.Draw(image)
    draw.ellipse([620, 60, 720, 160], fill=(255, 220, 90), outline=INK, width=5)
    # The church.
    draw.rectangle([90, 230, 330, 520], fill=(250, 240, 225), outline=INK, width=6)
    draw.polygon([(70, 240), (210, 120), (350, 240)], fill=(200, 80, 70), outline=INK, width=6)
    draw.rectangle([200, 60, 220, 130], fill=INK)
    draw.rectangle([180, 80, 240, 96], fill=INK)
    draw.rounded_rectangle(
        [180, 400, 240, 520], radius=28, fill=(130, 80, 50), outline=INK, width=5
    )
    # The car park: cars squeezed in every direction.
    draw.rectangle([0, 520, 800, 800], fill=(120, 120, 130))
    cars = [
        (380, 560, (230, 70, 70)),
        (520, 590, (60, 140, 220)),
        (650, 545, (250, 190, 60)),
        (420, 680, (90, 180, 110)),
        (580, 700, (160, 90, 200)),
        (150, 650, (240, 130, 60)),
    ]
    for x, y, colour in cars:
        draw.rounded_rectangle(
            [x, y, x + 140, y + 60], radius=18, fill=colour, outline=INK, width=5
        )
        draw.rounded_rectangle(
            [x + 25, y - 30, x + 110, y + 5], radius=12, fill=colour, outline=INK, width=5
        )
        draw.ellipse([x + 15, y + 45, x + 45, y + 75], fill=INK)
        draw.ellipse([x + 95, y + 45, x + 125, y + 75], fill=INK)
    # A worried little figure looking for a space.
    draw.ellipse([700, 420, 750, 470], fill=(255, 220, 190), outline=INK, width=4)
    draw.line([(725, 470), (725, 540)], fill=INK, width=6)
    draw.line([(725, 490), (690, 450)], fill=INK, width=6)
    draw.line([(725, 490), (760, 450)], fill=INK, width=6)
    draw.ellipse([660, 330, 790, 400], fill="white", outline=INK, width=4)
    draw.text((715, 352), "?!", fill=INK)
    return _jpeg(image)


def cartoon_choir() -> bytes:
    size = (800, 1000)
    image = _vertical(size, (255, 240, 220), (255, 210, 190))
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 720, 800, 1000], fill=(150, 90, 60))
    draw.rectangle([0, 700, 800, 730], fill=(110, 60, 40))
    singers = [(110, 520), (250, 470), (400, 440), (550, 470), (690, 520)]
    robes = [(150, 60, 80), (60, 80, 160), (150, 60, 80), (60, 80, 160), (150, 60, 80)]
    for (x, y), robe in zip(singers, robes, strict=True):
        draw.polygon(
            [(x - 60, 720), (x + 60, 720), (x + 40, y + 70), (x - 40, y + 70)],
            fill=robe,
            outline=INK,
        )
        draw.ellipse([x - 50, y - 50, x + 50, y + 50], fill=(255, 220, 190), outline=INK, width=5)
        draw.ellipse([x - 22, y - 15, x - 12, y - 5], fill=INK)
        draw.ellipse([x + 12, y - 15, x + 22, y - 5], fill=INK)
        draw.ellipse([x - 16, y + 10, x + 16, y + 34], fill=(120, 30, 40), outline=INK, width=3)
    # Notes in every key: one of them clearly off.
    for i, (x, y) in enumerate([(160, 330), (320, 280), (470, 250), (620, 300)]):
        colour = (220, 40, 40) if i == 2 else INK
        draw.ellipse([x - 18, y - 12, x + 18, y + 12], fill=colour)
        draw.line([(x + 16, y), (x + 16, y - 70)], fill=colour, width=6)
    draw.text((455, 190), "?", fill=(220, 40, 40))
    return _jpeg(image)


STYLES: dict[str, Callable[[], bytes]] = {
    "stained-glass": stained_glass,
    "sunrise-cross": sunrise_cross,
    "night-star": night_star,
    "dove": dove,
    "candle": candle,
    "notes": notes,
    "galilee-boat": galilee_boat,
    "cartoon-parking": cartoon_parking,
    "cartoon-choir": cartoon_choir,
}


def picture(style: str) -> bytes:
    return STYLES.get(style, sunrise_cross)()
