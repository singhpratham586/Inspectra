"""Render original, replayable README specimens and the seven-stage walkthrough.

Run from the repository root with python -m scripts.readme_art after npm ci in
apps/web. Uses only local Fontsource packages, procedural ML frames and actual
model predictions. No recordings or user uploads enter this script.
"""

from functools import lru_cache
from math import cos, pi, sin
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont

import ml

OUT = Path("docs/media")
FONT = Path("apps/web/node_modules")
SANS = FONT / "@fontsource-variable/geist/files/geist-latin-wght-normal.woff2"
MONO = FONT / "@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-400-normal.woff2"
BG = "#0b0e13"
BORDER = "#293440"
TEXT = "#f0f4f8"
MUTED = "#a0adba"
MINT = "#5be8cf"
RED = "#ff7974"
GREEN = "#6add9b"
W = 1120


@lru_cache(maxsize=40)
def font(size, weight):
    face = ImageFont.truetype(SANS if weight else MONO, size)
    if weight:
        face.set_variation_by_axes([weight])
    return face


def text(draw, xy, content, size, color=TEXT, weight=0, anchor="lm"):
    draw.text(xy, content, font=font(size, weight), fill=color, anchor=anchor)


def save(name, frames, duration, still):
    frames[still].save(OUT / f"{name}.png", optimize=True)
    # A common palette keeps all unchanged areas identical between frames.
    palette_source = Image.new("RGB", (W, frames[0].height * 3))
    for i, frame in enumerate((frames[0], frames[still], frames[-1])):
        palette_source.paste(frame, (0, i * frames[0].height))
    palette = palette_source.quantize(colors=208)
    values = palette.getpalette()[: 208 * 3]
    for color in (BG, BORDER, TEXT, MUTED, MINT, RED, GREEN, "#ffdf2e", "#ff2336"):
        values.extend(ImageColor.getrgb(color))
    values.extend(v for i in range(39) for v in (16 + 2 * i, 37 + 5 * i, 33 + 4 * i))
    palette.putpalette(values)
    frames = [frame.quantize(palette=palette, dither=Image.Dither.NONE) for frame in frames]
    frames[0].save(
        OUT / f"{name}.gif",
        save_all=True,
        append_images=frames[1:],
        duration=duration,
        loop=0,
        disposal=1,
        optimize=True,
    )
    with Image.open(OUT / f"{name}.gif") as animation:
        for i in range(animation.n_frames):
            animation.seek(i)
            animation.load()
        print(name, animation.n_frames, "frames", (OUT / f"{name}.gif").stat().st_size, "bytes")


def mark(frame, x, y, size):
    # Same blade geometry as apps/web/public/mark.svg.
    tile = Image.new("RGBA", (size * 4, size * 4))
    pen = ImageDraw.Draw(tile)
    for i in range(3):
        angle = 2 * pi * i / 3
        polygon = []
        for a, b in [(2, 10), (19, 0), (26, 4), (8, 15), (8, 32), (2, 28)]:
            u, v = a - 20, b - 20
            polygon.append(
                (
                    (20 + u * cos(angle) - v * sin(angle)) * size / 10,
                    (20 + u * sin(angle) + v * cos(angle)) * size / 10,
                )
            )
        pen.polygon(polygon, MINT)
    tile = tile.resize((size, size), Image.Resampling.LANCZOS)
    frame.paste(tile, (x, y), tile)


def brackets(draw, box, color, length=16, width=2):
    x0, y0, x1, y1 = box
    for x, dx in ((x0, 1), (x1, -1)):
        for y, dy in ((y0, 1), (y1, -1)):
            draw.line([(x + length * dx, y), (x, y), (x, y + length * dy)], color, width=width)


def hero():
    h = 392
    yy, xx = np.mgrid[0:h, 0:W]
    radial = np.hypot(xx - 853, yy - 196)
    glow = np.exp(-np.square(radial / 285))
    bg = np.array([10, 13, 17]) + glow[..., None] * np.array([10, 19, 23])
    frame = Image.fromarray(bg.astype("uint8"))
    pen = ImageDraw.Draw(frame, "RGBA")
    for x in range(595, W, 43):
        pen.line((x, 0, x, h), (139, 178, 192, 15))
    for y in range(24, h, 43):
        pen.line((578, y, W, y), (139, 178, 192, 15))
    for x in (595, 1070):
        for y in (24, 196, 368):
            pen.line((x - 4, y, x + 4, y), BORDER)
            pen.line((x, y - 4, x, y + 4), BORDER)
    for radius in [193, 225, 260]:
        pen.ellipse(
            (853 - radius, 196 - radius, 853 + radius, 196 + radius), outline=(166, 193, 204, 42)
        )
    for i in range(120):
        a = pi * i / 60
        r = 212 if i % 5 == 0 else 217
        pen.line(
            (853 + cos(a) * r, 196 + sin(a) * r, 853 + cos(a) * 221, 196 + sin(a) * 221),
            (160, 190, 203, 86),
        )
    ring = ml.sample("normal").resize((362, 362), Image.Resampling.LANCZOS)
    alpha = Image.fromarray(np.uint8(np.clip((177 - radial[15:377, 672:1034]) * 18, 0, 255)))
    frame.paste(ring, (672, 15), alpha)
    pen = ImageDraw.Draw(frame)
    brackets(pen, (681, 24, 1025, 368), MINT, 24)
    pen.line((843, 196, 863, 196), MINT)
    pen.line((853, 186, 853, 206), MINT)
    pen.line((65, 110, 103, 110), MINT, 2)
    text(pen, (119, 110), "COMPUTER VISION    /    FLANGE-256", 16, MINT)
    mark(frame, 60, 157, 74)
    text(pen, (150, 194), "INSPECTRA", 74, TEXT, 680)
    text(pen, (64, 276), "Industrial visual inspection", 33, MUTED, 465)
    frames = []
    for i in range(40):
        frame_i = frame.copy()
        pen = ImageDraw.Draw(frame_i, "RGBA")
        t = i / 39
        y = round(25 + 340 * t)
        strength = min(1, t * 7, (1 - t) * 7)
        for dy in range(-22, 23):
            intensity = int(strength * max(0, 1 - abs(dy) / 23) ** 2 * 104)
            if 24 <= y + dy <= 368:
                pen.line((678, y + dy, 1028, y + dy), (57, 250, 212, intensity))
        pen.line((677, y, 1029, y), (131, 255, 226, int(255 * strength)), 2)
        frames.append(frame_i)
    save("hero", frames, [90] * 39 + [780], 26)


def icon(index, color):
    tile = Image.new("RGBA", (240, 240))
    draw = ImageDraw.Draw(tile)

    def line(*points):
        draw.line([(4 * x, 4 * y) for x, y in points], color, width=10, joint="curve")

    def circle(x, y, r):
        draw.ellipse(((x - r) * 4, (y - r) * 4, (x + r) * 4, (y + r) * 4), outline=color, width=10)

    def rect(x, y, u, v):
        draw.rounded_rectangle((4 * x, 4 * y, 4 * u, 4 * v), radius=8, outline=color, width=10)

    if index == 0:
        for y in (6, 32):
            for x in (6, 32):
                rect(x, y, x + 20, y + 20)
    elif index == 1:
        for y, x in ((14, 20), (30, 41), (46, 26)):
            line((5, y), (x - 5, y))
            line((x + 5, y), (55, y))
            circle(x, y, 5)
    elif index == 2:
        for dx, dy in [(10, 10), (10, 48), (48, 10), (48, 48)]:
            line((dx, dy), (29, 29))
            circle(dx, dy, 5)
        circle(29, 29, 9)
    elif index == 3:
        for x, dx in ((7, 1), (53, -1)):
            for y, dy in ((7, 1), (53, -1)):
                line((x + 14 * dx, y), (x, y), (x, y + 14 * dy))
        line((3, 30), (57, 30))
    elif index == 4:
        for y in (7, 23, 39):
            for x in (7, 23, 39):
                rect(x, y, x + 12, y + 12)
        draw.rectangle((156, 28, 204, 76), color)
        draw.rectangle((92, 92, 140, 140), color)
    elif index == 5:
        circle(23, 16, 10)
        line((6, 52), (6, 45), (11, 37), (17, 34), (29, 34), (35, 36))
        line((32, 46), (39, 53), (55, 34))
    else:
        line((17, 14), (17, 44))
        line((17, 41), (37, 32), (44, 25), (44, 14))
        circle(17, 10, 6)
        circle(17, 49, 6)
        circle(44, 10, 6)
    return tile.resize((52, 52), Image.Resampling.LANCZOS)


def pipeline():
    stages = ["Dataset", "Preprocess", "Train or fit", "Inference", "Anomaly map", "Review", "Feedback"]
    notes = [
        "Register split-isolated steel flange images.",
        "Normalise orientation and sample 128 × 128 luminance.",
        "Optimise reconstruction or fit the normal patch memory.",
        "Score one part with a registered checkpoint.",
        "Project local distances back to source pixels.",
        "Record a judgement without changing the prediction.",
        "Link each correction to its original model version.",
    ]
    frames = []
    for i, note in enumerate(notes):
        canvas = Image.new("RGB", (W, 247), BG)
        pen = ImageDraw.Draw(canvas)
        text(pen, (30, 29), "PIPELINE WALKTHROUGH", 16, MUTED)
        text(pen, (W - 30, 29), f"0{i + 1}  /  07", 16, MINT, anchor="rm")
        for j, label in enumerate(stages):
            x = 95 + 155 * j
            if j < 6:
                pen.line((x + 39, 98, x + 116, 98), BORDER, 2)
                pen.line(((x + 109, 93), (x + 116, 98), (x + 109, 103)), BORDER, 2)
            tile = icon(j, MINT if i == j else MUTED)
            canvas.paste(tile, (x - 26, 72), tile)
            text(pen, (x, 151), label, 19, MINT if i == j else TEXT, 530, "mm")
        pen.line((30, 183, W - 30, 183), BORDER)
        pen.line((44 + 155 * i, 183, 146 + 155 * i, 183), MINT, 2)
        text(pen, (W // 2, 214), note, 20, MUTED, 480, "mm")
        for tick in range(7):
            frame = canvas.copy()
            if i < 6:
                x = 95 + 155 * i + 39 + tick * 12
                pen = ImageDraw.Draw(frame)
                pen.ellipse((x - 4, 94, x + 4, 102), fill=MINT)
            frames.append(frame)
    save("pipeline", frames, [590, 90, 90, 90, 90, 90, 90] * 7, 21)


def defect():
    frames = []
    base = Image.new("RGB", (W, 410), BG)
    pen = ImageDraw.Draw(base)
    text(pen, (36, 32), "FLANGE-256    /    SYNTHETIC DEMO", 17, MUTED)
    text(pen, (W - 36, 32), "patch-v1", 18, MINT, anchor="rm")
    pen.line((36, 61, W - 36, 61), BORDER)
    images = [ml.sample(k) for k in ("normal", "scratch")]
    decisions = [ml.predict(image, "patch-v1") for image in images]
    assert (
        decisions[0]["score"] < decisions[0]["threshold"]
        and decisions[1]["score"] > decisions[1]["threshold"]
    )
    images[1].save(OUT / "sample-input.png", optimize=True)
    positions = [(51, 84), (404, 84)]
    for i, (x, y) in enumerate(positions):
        base.paste(images[i], (x, y))
        brackets(pen, (x, y, x + 256, y + 256), BORDER)
        score = decisions[i]["score"]
        text(
            pen,
            (x + 128, 370),
            f"{'PASS' if i == 0 else 'FAIL'}    {score:.3f}",
            21,
            GREEN if i == 0 else RED,
            anchor="mm",
        )
    d = decisions[1]
    bbox = d["bbox"]
    x0, y0, x1, y1 = bbox
    center = ((x0 + x1) // 2, (y0 + y1) // 2)
    area = (center[0] - 46, center[1] - 46, center[0] + 46, center[1] + 46)
    pen.line([(668, 179), (718, 179), (765, 125), (805, 125)], BORDER, width=2)
    text(pen, (925, 318), "Scratch detail", 23, TEXT, 550, "mm")
    text(pen, (925, 361), f"Cutoff  {d['threshold']:.3f}", 18, MUTED, anchor="mm")
    levels = [i / 12 for i in range(13)] + [i / 12 for i in range(11, 0, -1)]
    for opacity in levels:
        canvas = base.copy()
        source = images[1].convert("RGBA")
        result = Image.alpha_composite(source, d["heatmap"])
        blended = Image.blend(source, result, opacity).convert("RGB")
        canvas.paste(blended, positions[1])
        brackets(ImageDraw.Draw(canvas), (404, 84, 660, 340), BORDER)
        canvas.paste(blended.crop(area).resize((208, 208), Image.Resampling.LANCZOS), (821, 82))
        pen = ImageDraw.Draw(canvas, "RGBA")
        brackets(pen, (821, 82, 1029, 290), MUTED, 12)
        brackets(pen, (x0 + 398, y0 + 78, x1 + 410, y1 + 90), (255, 121, 116, round(opacity * 255)), 9)
        frames.append(canvas)
    save("defect", frames, [1200] + [90] * 11 + [1700] + [90] * 11, 12)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    hero()
    pipeline()
    defect()
