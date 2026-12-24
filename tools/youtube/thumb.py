"""Thumbnails for match videos, 1280x720 JPEG.

    python thumb.py plan.json out_dir [name ...]

plan.json is a list of thumbnails. All of them take:
  name    file name without .jpg
  style   words | score | streak | versus
  image   a frame from the match (16:9, 1920x1080 or larger)
  box     optional [x, y, width] of the part of the frame to use, in its own pixels (height follows, 16:9)
  side    where the words stand: left (default) or right; the fight should be on the other side

words:   lines [["NO", "white"], ["HUMAN", "gold"]]
score:   ours, theirs (units lost), so theirs=191 ours=7 draws 191 KILLS, 7 LOST
streak:  results "LLW" against this opponent, oldest first; the last one is this video
versus:  image and box are our half, image2 and box2 the other half; left, right = the two labels

Keep words few: at phone size a thumbnail is about 4 cm wide. YouTube puts the video length
over the bottom right corner, so nothing is drawn there.
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
W, H = 1920, 1080  # drawn large, saved at 1280x720
COLOURS = {"white": (255, 255, 255), "gold": (255, 208, 40), "red": (255, 66, 54), "green": (64, 214, 110)}
BLACK = (5, 7, 12)
MARGIN = 70
BRIGHTER = [min(255, int(255 * (v / 255) ** 0.68 * 1.05)) for v in range(256)] * 3


def font(size):
    return ImageFont.truetype(str(HERE / "Anton.ttf"), size)


def frame(path, box=None, size=(W, H)):
    """The part of the picture we use, brighter and with more colour than the game draws it."""
    im = Image.open(path).convert("RGB")
    x, y, w = box or (0, 0, im.width)
    h = w * size[1] / size[0]
    if x < 0 or y < 0 or x + w > im.width or y + h > im.height + 1:
        raise ValueError(f"box {box} leaves the picture {im.size}")
    im = im.resize(size, Image.LANCZOS, box=(x, y, x + w, min(im.height, y + h)))
    im = ImageEnhance.Color(im.point(BRIGHTER)).enhance(1.45)
    im = ImageEnhance.Contrast(im).enhance(1.12)
    return im.filter(ImageFilter.UnsharpMask(3, 70, 2))


def shade(im, side, reach=0.62, strength=0.86):
    """Darken the side the words stand on."""
    line = Image.new("L", (96, 1))
    for i in range(96):
        far = i / 95 if side == "left" else 1 - i / 95
        line.putpixel((i, 0), int(255 * strength * max(0, 1 - far / reach) ** 0.8))
    im.paste(BLACK, (0, 0), line.resize(im.size, Image.BICUBIC))


def text(im, xy, words, size, colour, anchor="ls"):
    """Letters with a black outline and a soft shadow. Returns the box they fill."""
    f, edge = font(size), max(6, size // 24)
    small = Image.new("L", (im.width // 4, im.height // 4))
    ImageDraw.Draw(small).text((xy[0] / 4, xy[1] / 4 + size / 60), words, font=font(size // 4), fill=230, anchor=anchor, stroke_width=edge // 3)
    im.paste(BLACK, (0, 0), small.filter(ImageFilter.GaussianBlur(5)).resize(im.size, Image.BICUBIC))
    d = ImageDraw.Draw(im)
    d.text(xy, words, font=f, fill=COLOURS[colour], anchor=anchor, stroke_width=edge, stroke_fill=BLACK)
    return d.textbbox(xy, words, font=f, anchor=anchor, stroke_width=edge)


def fit(words, width, tallest):
    """The largest letters that keep the words inside the width."""
    size = tallest
    while font(size).getlength(words) > width:
        size -= 4
    return size


def stack(im, lines, side, width=1000, tallest=470):
    """Lines of words above each other, centred in height, each as wide as it can be."""
    sizes = [fit(w, width, tallest) for w, _ in lines]
    heights = [-font(s).getbbox(w, anchor="ls")[1] for s, (w, _) in zip(sizes, lines)]
    gap = 50
    y = (H - sum(heights) - gap * (len(lines) - 1)) / 2
    for size, height, (words, colour) in zip(sizes, heights, lines):
        y += height
        text(im, (MARGIN, y) if side == "left" else (W - MARGIN, y), words, size, colour, "ls" if side == "left" else "rs")
        y += gap


def words(p):
    side = p.get("side", "left")
    im = frame(p["image"], p.get("box"))
    shade(im, side)
    stack(im, p["lines"], side, p.get("width", 1000))
    return im


def score(p):
    side = p.get("side", "left")
    im = frame(p["image"], p.get("box"))
    shade(im, side, 0.55)
    x = 370 if side == "left" else W - 370
    text(im, (x, 480), str(p["theirs"]), fit(str(p["theirs"]), 580, 440), "gold", "ms")
    text(im, (x, 660), "KILLS", 170, "white", "ms")
    text(im, (x, 885), f"{p['ours']} LOST", 170, "red", "ms")
    return im


def streak(p):
    im = frame(p["image"], p.get("box"))
    im.paste(BLACK, (0, 0), Image.new("L", im.size, 70))
    n = len(p["results"])
    side = min(470, (W - 2 * MARGIN - 50 * (n + 1)) // n)
    x = (W - n * side - 50 * (n - 1) - 100) // 2
    y = (H - side) // 2
    for i, r in enumerate(p["results"]):
        last = i == n - 1
        grow = 50 if last else 0
        box = [x, y - grow, x + side + 2 * grow, y + side + grow]
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([box[0] - 16, box[1] - 16, box[2] + 16, box[3] + 16], 56, fill=COLOURS["white"] if last else BLACK)
        d.rounded_rectangle(box, 44, fill={"W": (24, 160, 74), "L": (196, 32, 36), "T": (110, 118, 130)}[r])
        size = int((box[3] - box[1]) * 0.78)
        d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), r, font=font(size), fill=COLOURS["white"], anchor="mm")
        x += side + 50
    return im


def versus(p):
    im = frame(p["image"], p.get("box"))
    other = frame(p["image2"], p.get("box2"))
    top, foot, thick = 1090, 830, 16  # where the slanted line meets the top and bottom edge
    mask = Image.new("L", im.size)
    ImageDraw.Draw(mask).polygon([(top, 0), (W, 0), (W, H), (foot, H)], fill=255)
    im.paste(other, (0, 0), mask)
    dark = Image.linear_gradient("L").resize((W, 480)).point(lambda v: int(v * 0.85))
    im.paste(BLACK, (0, H - 480), dark)
    ImageDraw.Draw(im).polygon([(top - thick, 0), (top + thick, 0), (foot + thick, H), (foot - thick, H)], fill=COLOURS["white"])
    text(im, (MARGIN, H - 80), p["left"], fit(p["left"], 740, 400), "white")
    text(im, (960, H - 80), p["right"], fit(p["right"], 560, 400), "gold")  # clear of the video length
    return im


def versus_name(image, ours, foe, out):
    """The thumbnail for a match nobody wrote words for: a close-up of the biggest fight and who we play."""
    im = words({"image": image, "lines": [[ours.upper(), "white"], [f"VS {foe}".upper(), "gold"]], "width": 900})
    im.resize((1280, 720), Image.LANCZOS).save(out, quality=92)


STYLES = {"words": words, "score": score, "streak": streak, "versus": versus}

if __name__ == "__main__":
    plan, out, only = json.load(open(sys.argv[1])), Path(sys.argv[2]), sys.argv[3:]
    out.mkdir(parents=True, exist_ok=True)
    for p in plan:
        if only and p["name"] not in only:
            continue
        STYLES[p["style"]](p).resize((1280, 720), Image.LANCZOS).save(out / f"{p['name']}.jpg", quality=92)
        print(p["name"])
