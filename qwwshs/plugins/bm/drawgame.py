"""看曲绘猜曲名和九宫格拼图。"""

import random
from io import BytesIO

from PIL import Image, ImageDraw, ImageFilter, ImageStat

from .chartpreview import ConnectUnavailable
from .render import _font
from .song import find_cover


def _tiles(image, cols, rows=None):
    if rows is None:
        rows = cols
    w, h = image.size
    return [
        image.crop((x*w//cols, y*h//rows, (x+1)*w//cols, (y+1)*h//rows))
        for y in range(rows) for x in range(cols)
    ]


def _hard_effect(clue):
    effect = random.choice(("blur", "mask", "both"))
    if effect in ("blur", "both"):
        clue = clue.filter(ImageFilter.GaussianBlur(random.uniform(0.6, 1.6)))
    if effect in ("mask", "both"):
        color = random.choice(((255, 0, 0), (0, 255, 0), (0, 0, 255)))
        clue = Image.blend(clue, Image.new("RGB", clue.size, color), random.uniform(0.2, 0.45))
    return clue


def render_draw(songs, sort, *, hard=False):
    count = (4 if hard else 1) if sort else (20 if hard else 9)
    symbols = "123456789ABC"
    names = list(songs)
    random.shuffle(names)
    seen = set()
    covers = []
    for name in names:
        path = find_cover(name, songs[name])
        if not path:
            continue
        try:
            with Image.open(path) as source:
                cover = source.convert("RGB").resize((960, 720), Image.Resampling.LANCZOS)
        except (OSError, ValueError):
            continue
        fingerprint = cover.resize((32, 24)).tobytes()
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        if sort and not covers:
            tiles = _tiles(cover, 3)
            if len({tile.tobytes() for tile in tiles}) < 9:
                continue
        covers.append((name, cover))
        if len(covers) < count:
            continue
        if sort:
            name = covers[0][0]
            if hard:
                tiles.extend(random.choice(_tiles(img, 3)) for _, img in covers[1:])
                colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
                masks = random.sample(colors * 3, 9) + random.sample(colors, 3)
                tiles = [Image.blend(tile, Image.new("RGB", tile.size, color), 0.5)
                         for tile, color in zip(tiles, masks)]
            order = list(range(len(tiles)))
            while order[:9] == list(range(9)):
                random.shuffle(order)
            options = [tiles[i] for i in order]
            answer = "".join(symbols[order.index(i)] for i in range(9))
            break
        else:
            index = random.randrange(count)
            name, cover = covers[index]
            parts = _tiles(cover, 6 if hard else 4, 4)
            clue = random.choice([p for p in parts if max(ImageStat.Stat(p).stddev) > 8] or parts)
            if hard:
                clue = _hard_effect(clue)
            out = BytesIO()
            clue.resize((256 if hard else 384, 288), Image.Resampling.LANCZOS).save(out, "JPEG", quality=93)
            return out.getvalue(), str(index + 1), [(song, "") for song, _ in covers]
    else:
        raise ConnectUnavailable("可用曲绘不足，暂时无法出题。")

    cols = 4 if hard else 3
    width = 16 + cols * 336
    board = Image.new("RGB", (width, 16 + len(options) // cols * 296), "#101928")
    draw = ImageDraw.Draw(board)
    font = _font(30, bold=True)
    for i, image in enumerate(options):
        x, y = 16 + i % cols * 336, 16 + i // cols * 296
        board.paste(image, (x, y))
        draw.text((x + 160, y + 260), symbols[i], font=font, fill="white", anchor="mm")
    out = BytesIO()
    board.save(out, "JPEG", quality=93)
    return out.getvalue(), answer, [(name, "")]
