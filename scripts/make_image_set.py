"""Build PNG orders with shaped Indic text and a separate, ID-matched text control."""
import argparse
import io
import os
import random
import sys
from functools import lru_cache
from itertools import groupby
from pathlib import Path

import uharfbuzz as hb
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.mm_cases import sample_cases, write_jsonl
from scripts.score import read_records
from orderpatch.validate import validate_input

STYLES = {"chat": "segoeui.ttf", "slip": "consola.ttf", "note": "segoepr.ttf"}
INDIC = "Nirmala.ttc"  # first face is Nirmala UI Regular
SIZE = 34


@lru_cache
def font(name):
    folder = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    return hb.Font(hb.Face((folder / name).read_bytes()))


def block(c):
    # Keep different Indic scripts in separate shaping runs, even next to Latin SKUs.
    return ord(c) // 128 if 0x900 <= ord(c) < 0xD00 else 0


@lru_cache(maxsize=4096)
def word(text, style):
    raster = hb.RasterDraw()
    x = 0.
    for script, chars in groupby(text, block):
        run = "".join(chars)
        name = INDIC if script else STYLES[style]
        face = font(name)
        for c in run:
            if not face.get_nominal_glyph(ord(c)):
                raise ValueError(f"{name} has no glyph for U+{ord(c):04X}")
        buf = hb.Buffer()
        buf.add_str(run)
        buf.guess_segment_properties()
        hb.shape(face, buf)
        scale = SIZE / face.face.upem
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            raster.transform = (scale, 0, 0, scale, x + pos.x_offset * scale, pos.y_offset * scale)
            if not info.codepoint or not raster.draw_glyph_or_fail(face, info.codepoint):
                raise ValueError(f"missing shaped glyph in {run!r} ({name})")
            x += pos.x_advance * scale
    bitmap = raster.render()
    left, bottom, w, h, stride = bitmap.extents
    if not w or not h:
        raise ValueError(f"empty raster for {text!r}")
    mask = Image.frombytes("L", (w, h), bitmap.buffer, "raw", "L", stride, -1)
    return mask, left, bottom + h, max(round(x), left + w)


def layout(message, style):
    lines = []
    for paragraph in message.splitlines():
        line, x = [], 0
        for token in paragraph.split():
            mask, left, top, width = word(token, style)
            if line and x + width > 735:
                lines.append(line)
                line, x = [], 0
            line.append((x + left, top, mask))
            x += width + 12
        lines.append(line)
    if not any(lines):
        raise ValueError("empty customer message")
    return lines


def render(message, style, seed):
    rng = random.Random(seed)
    lines = layout(message, style)
    glyphs = [g for line in lines for g in line]
    width = max(420, max(x + mask.width for x, _, mask in glyphs))
    above = max(37, max(top for _, top, _ in glyphs))
    step = above + max(14, max(mask.height - top for _, top, mask in glyphs)) + 10
    w, h = width + 160, step * len(lines) + 152
    bg = {"chat": "#e8ece7", "slip": "#cbcfcf", "note": "#d2d7d7"}[style]
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    if style == "chat":
        for y in range(0, h, 44):
            for x in range(y % 41, w, 68):
                d.arc((x, y, x + 20, y + 18), 25, 285, "#dce4dc", 2)
        d.rounded_rectangle((40, 37, w - 80, h - 35), 20, "#c5d2c9")
        d.rounded_rectangle((40, 35, w - 80, h - 38), 20, "white")
        d.polygon([(24, 35), (70, 35), (50, 63)], "white")
        d.text((w - 104, h - 49), f"{rng.randrange(1,13)}:{rng.randrange(60):02} pm",
               fill="#637372", anchor="rs", font_size=20)
        x0, y0, ink = 66, 56, "#132326"
    elif style == "slip":
        d.rectangle((38, 21, w - 32, h - 17), "#b6bbbb")
        d.rectangle((34, 16, w - 36, h - 21), "#fafaf8")
        d.text((80, 32), "ORDER SLIP", fill="#353535", font_size=21)
        for y in (65, h - 60):
            for x in range(80, w - 82, 15):
                d.line((x, y, x + 8, y), "#707070", 2)
        x0, y0, ink = 80, 79, "#252525"
    else:
        d.rectangle((29, 20, w - 25, h - 16), "#b6bcbc")
        d.rectangle((25, 16, w - 29, h - 20), "#fdfcf5")
        for y in range(76 + above + 5, h - 20, step):
            d.line((26, y, w - 30, y), "#b1cfdb", 2)
        d.line((64, 17, 64, h - 21), "#d89b9a", 2)
        x0, y0, ink = 82, 76, "#163b71"
    for i, line in enumerate(lines):
        for x, top, mask in line:
            jitter = rng.randint(-3, 3) if style == "note" else 0
            img.paste(ink, (x0 + x, y0 + i * step + above - top + jitter), mask)
    img = img.rotate(rng.uniform(-2, 2), Image.Resampling.BICUBIC, expand=True, fillcolor=bg)
    img = img.filter(ImageFilter.GaussianBlur(rng.uniform(.25, .65)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=rng.randint(68, 91))
    buf.seek(0)
    with Image.open(buf) as jpeg:
        return jpeg.convert("RGB")


def build(dest, fresh=None):
    rows = sample_cases(200)
    if fresh and fresh.is_file():
        rows.extend(read_records(fresh).values())
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("duplicate ID between frozen and fresh sets")
    styles = []
    for size in (200, len(rows) - 200):
        batch = [list(STYLES)[i % len(STYLES)] for i in range(size)]
        random.Random(11).shuffle(batch)
        styles.extend(batch)
    dest.mkdir(parents=True, exist_ok=True)
    manifest, controls = [], []
    for i, (row, style) in enumerate(zip(rows, styles)):
        inp = row["input"].copy()
        validate_input(inp)
        message = inp.pop("message")
        name = f"order_{i:04}.png"
        render(message, style, row["id"]).save(dest / name)
        manifest.append(dict(id=row["id"], image=name, style=style, input=inp, gold=row["output"],
                             language=row["language"], script=row["script"],
                             source="bench" if i < 200 else "fresh"))
        controls.append(dict(id=row["id"], message=message))
    write_jsonl(dest / "controls.jsonl", controls)
    write_jsonl(dest / "manifest.jsonl", manifest)
    print(f"Wrote {len(rows)} images ({len(rows) - 200} fresh) to {dest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data/image_set")
    parser.add_argument("--fresh", type=Path, default=ROOT / "bench/fresh_v0.jsonl",
                        help="completed fresh_test.jsonl, absent until finalized")
    args = parser.parse_args()
    build(args.out, args.fresh)
