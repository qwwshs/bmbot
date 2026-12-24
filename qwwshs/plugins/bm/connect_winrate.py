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
    except Exception:
        db.close()
        raise
    return db


def record(path: Path, uid: str, one: bool, won: bool):
    with closing(_open(path)) as db, db:
        db.execute("""
            INSERT INTO connect_stats (uid, games, wins, one_games, one_wins)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(uid) DO UPDATE SET
                games = games + excluded.games, wins = wins + excluded.wins,
                one_games = one_games + excluded.one_games,
                one_wins = one_wins + excluded.one_wins
        """, (uid, int(not one), int(won and not one), int(one), int(won and one)))


def _stat(games: int, wins: int) -> str:
    if not games:
        return "0 局 · 暂无胜率"
    return f"{wins} 胜 / {games} 局 · 胜率 {wins / games:.1%}"


def summary(path: Path, uid: str) -> str:
    with closing(_open(path)) as db:
        row = db.execute("""
            SELECT games, wins, one_games, one_wins
            FROM connect_stats WHERE uid = ?
        """, (uid,)).fetchone()
    games, wins, one_games, one_wins = row or (0, 0, 0, 0)
    return (
        f"猜猜谱  {_stat(games, wins)}\n"
        f"连单谱  {_stat(one_games, one_wins)}"
    )
