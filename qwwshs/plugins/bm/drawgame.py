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


def render_draw(songs, sort):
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
        if sort:
            tiles = _tiles(cover, 3)
            if len({tile.tobytes() for tile in tiles}) < 9:
                continue
            order = list(range(9))
            while order == list(range(9)):
                random.shuffle(order)
            options = [tiles[i] for i in order]
            answer = "".join(str(order.index(i) + 1) for i in range(9))
            break
        covers.append((name, cover))
        if len(covers) == 9:
            index = random.randrange(9)
            name, cover = covers[index]
            parts = _tiles(cover, 4)
            clue = random.choice([p for p in parts if max(ImageStat.Stat(p).stddev) > 8] or parts)
            options = [img.resize((320, 240), Image.Resampling.LANCZOS) for _, img in covers]
            answer = str(index + 1)
            break
    else:
        raise ConnectUnavailable("可用曲绘不足，暂时无法出题。")

    offset = 0 if sort else 320
    board = Image.new("RGB", (1024, 904 + offset), "#101928")
    draw = ImageDraw.Draw(board)
    font = _font(30, bold=True)
    if not sort:
        board.paste(clue.resize((384, 288), Image.Resampling.LANCZOS), (320, 16))
    for i, image in enumerate(options):
        x, y = 16 + i % 3 * 336, offset + 16 + i // 3 * 296
        board.paste(image, (x, y))
        draw.text((x + 160, y + 260), str(i + 1), font=font, fill="white", anchor="mm")
    out = BytesIO()
    board.save(out, "JPEG", quality=93)
    return out.getvalue(), answer, [(name, "")]
