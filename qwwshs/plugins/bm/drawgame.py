"""曲绘九选一和九宫格拼图。"""

import random
from io import BytesIO

from PIL import Image, ImageDraw, ImageStat

from .chartpreview import ConnectUnavailable
from .render import _font
from .song import find_cover


def _tiles(image, n):
    w, h = image.size
    return [
        image.crop((x*w//n, y*h//n, (x+1)*w//n, (y+1)*h//n))
        for y in range(n) for x in range(n)
    ]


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
            parts = _tiles(cover, 4)
            clue = random.choice([p for p in parts if max(ImageStat.Stat(p).stddev) > 8] or parts)
            options = [img.resize((320, 240), Image.Resampling.LANCZOS) for _, img in covers]
            answer = str(index + 1)
            break
    else:
        raise ConnectUnavailable("可用曲绘不足，暂时无法出题。")

    offset = 0 if sort else 320
    cols = (4 if sort else 5) if hard else 3
    width = 16 + cols * 336
    board = Image.new("RGB", (width, 16 + len(options) // cols * 296 + offset), "#101928")
    draw = ImageDraw.Draw(board)
    font = _font(30, bold=True)
    if not sort:
        board.paste(clue.resize((384, 288), Image.Resampling.LANCZOS), (width // 2 - 192, 16))
    for i, image in enumerate(options):
        x, y = 16 + i % cols * 336, offset + 16 + i // cols * 296
        board.paste(image, (x, y))
        draw.text((x + 160, y + 260), symbols[i] if sort else str(i + 1), font=font, fill="white", anchor="mm")
    out = BytesIO()
    board.save(out, "JPEG", quality=93)
    return out.getvalue(), answer, [(name, "")]
