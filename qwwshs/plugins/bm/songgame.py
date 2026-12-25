"""从 data/bm/audio 的本地 WAV 曲库生成 QQ 语音题。"""

import os
import random
import shutil
import subprocess
import wave
from array import array
from pathlib import Path

RATE = 24000


class SongUnavailable(Exception):
    pass


def _key(name):
    return "".join(c for c in name.casefold() if c.isalnum())


def library(songs, folder):
    files = {}
    for path in sorted(folder.glob("*")):
        if path.suffix.lower() == ".wav":
            files.setdefault(_key(path.stem), path)
    tracks = {}
    used = set()
    for name, entry in songs.items():
        for title in (name, entry.get("originalName")):
            if not title:
                continue
            path = files.get(_key(title))
            if not path or path in used:
                continue
            try:
                with wave.open(str(path)) as source:
                    duration = source.getnframes() / source.getframerate()
            except (OSError, EOFError, wave.Error):
                continue
            if duration >= 10:
                tracks[name] = (path, duration)
                used.add(path)
                break
    return tracks


def _ffmpeg(*args, data=None):
    return subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", *args, "pipe:1"],
        input=data, capture_output=True, timeout=10, check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
    ).stdout


def _has_enough_sound(samples):
    """按 100 ms 分窗，至少 80% 有声，连续低音量最多两窗。"""
    window = RATE // 10
    audible = quiet_run = 0
    for offset in range(0, len(samples), window):
        chunk = samples[offset:offset + window]
        if sum(map(abs, chunk)) > 150 * len(chunk):
            audible += len(chunk)
            quiet_run = 0
        else:
            quiet_run += len(chunk)
            if quiet_run > 2 * window:
                return False
    return bool(samples) and audible * 5 >= len(samples) * 4


def _clip(path, duration, seconds, effect):
    for _ in range(4):
        start = random.uniform(2, duration - seconds - 2)
        raw = _ffmpeg("-ss", str(start), "-i", str(path), "-t", str(seconds),
                      "-af", "anull" if effect == "areverse" else effect, "-ac", "1", "-ar", str(RATE), "-f", "s16le")
        samples = array("h", raw)
        if len(samples) >= RATE * seconds * .99 and _has_enough_sound(samples):
            if effect == "areverse":
                samples.reverse()
                return samples.tobytes()
            return raw
    raise SongUnavailable("片段过于安静，请重新开局。")


def render_song(songs, folder: Path, sort: bool, *, hard=False):
    if not shutil.which("ffmpeg"):
        raise SongUnavailable("猜歌需要安装 FFmpeg。")
    tracks = library(songs, Path(os.getenv("BM_SONG_DIR") or folder))
    count = (6 if hard else 4) if sort else (20 if hard else 9)
    if len(tracks) < count:
        raise SongUnavailable(f"可用音频不足，当前 {len(tracks)} 首，需要 {count} 首。")
    names = random.sample(list(tracks), count)
    picks = random.sample(range(count), 4 if sort else 1)
    effect = random.choice(("areverse", "atempo=1.25", "atempo=0.8")) if hard and not sort else "anull"
    seconds = (1.5 if sort else 1) if hard else 3
    gap = bytes(int(RATE * (.3 if hard else .5)) * 2)
    raw = gap.join(_clip(*tracks[names[i]], seconds, effect) for i in picks)
    audio = _ffmpeg("-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "pipe:0",
                    "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", str(RATE),
                    "-b:a", "64k", "-f", "mp3", data=raw)
    return audio, "".join(str(i + 1) for i in picks), [(name, None) for name in names]
