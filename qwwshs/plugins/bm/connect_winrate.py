"""个人胜率，按 QQ 号累计群聊和私聊战绩。"""

import sqlite3
from contextlib import closing
from pathlib import Path


def _open(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    try:
        db.execute("""
            CREATE TABLE IF NOT EXISTS connect_stats (
                uid TEXT PRIMARY KEY NOT NULL,
                games INTEGER, wins INTEGER, one_games INTEGER, one_wins INTEGER
            )
        """)
        # 旧库只保存总场次和胜场，无法推断历史连胜。
        db.execute("""
            CREATE TABLE IF NOT EXISTS connect_streaks (
                uid TEXT NOT NULL, one INTEGER NOT NULL,
                streak INTEGER NOT NULL, best INTEGER NOT NULL,
                PRIMARY KEY (uid, one)
            )
        """)
    except Exception:
        db.close()
        raise
    return db


def _stats_key(uid: str, draw: bool, hard: bool, song: bool = False) -> str:
    # 普通模式保留原有的 QQ 和 draw:QQ 键，兼容历史战绩。
    key = f"song:{uid}" if song else f"draw:{uid}" if draw else uid
    return f"hard:{key}" if hard else key


def record(path: Path, uid: str, one: bool, won: bool, *, draw: bool = False, hard: bool = False, song: bool = False):
    uid = _stats_key(uid, draw, hard, song)
    with closing(_open(path)) as db, db:
        db.execute("""
            INSERT INTO connect_stats (uid, games, wins, one_games, one_wins)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(uid) DO UPDATE SET
                games = games + excluded.games, wins = wins + excluded.wins,
                one_games = one_games + excluded.one_games,
                one_wins = one_wins + excluded.one_wins
        """, (uid, int(not one), int(won and not one), int(one), int(won and one)))
        db.execute("""
            INSERT INTO connect_streaks (uid, one, streak, best)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(uid, one) DO UPDATE SET
                streak = CASE WHEN excluded.streak THEN streak + 1 ELSE 0 END,
                best = CASE WHEN excluded.streak THEN max(best, streak + 1) ELSE best END
        """, (uid, int(one), int(won), int(won)))


def _stat(games: int, wins: int) -> str:
    if not games:
        return "0 局 · 暂无胜率"
    return f"{wins} 胜 / {games} 局 · 胜率 {wins / games:.1%}"


def summary(path: Path, uid: str) -> str:
    with closing(_open(path)) as db:
        sections = []
        for hard, title in ((False, "普通模式"), (True, "困难模式（hard）")):
            charts = _pair_summary(db, _stats_key(uid, False, hard), "猜猜谱", "连单谱")
            drawings = _pair_summary(db, _stats_key(uid, True, hard), "猜猜画", "连连画")
            songs = _pair_summary(db, _stats_key(uid, False, hard, song=True), "猜猜歌", "连连歌")
            sections.append(f"【{title}】\n{charts}\n{drawings}\n{songs}")
        return "\n\n".join(sections)


def _pair_summary(db, uid, guess, sort):
    row = db.execute("""
            SELECT games, wins, one_games, one_wins,
                   coalesce(a.streak, 0), coalesce(a.best, 0),
                   coalesce(b.streak, 0), coalesce(b.best, 0)
            FROM connect_stats AS s
            LEFT JOIN connect_streaks AS a ON a.uid = s.uid AND a.one = 0
            LEFT JOIN connect_streaks AS b ON b.uid = s.uid AND b.one = 1
            WHERE s.uid = ?
        """, (uid,)).fetchone()
    games, wins, one_games, one_wins, streak, best, one_streak, one_best = row or (0,) * 8
    return (
        f"{guess}  {_stat(games, wins)}\n"
        f"当前连胜 {streak} 局 · 最高连胜 {best} 局\n"
        f"{sort}  {_stat(one_games, one_wins)}\n"
        f"当前连胜 {one_streak} 局 · 最高连胜 {one_best} 局"
    )
