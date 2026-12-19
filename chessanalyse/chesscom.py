"""Partien über die öffentliche chess.com Published-Data-API laden.

Doku: https://www.chess.com/news/view/published-data-api
Kein Login nötig; chess.com bittet um einen aussagekräftigen User-Agent und
darum, Anfragen nacheinander (nicht parallel) zu stellen.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

API = "https://api.chess.com/pub"
USER_AGENT = "ChessAnalyse/0.1 (private research tool)"


@dataclass
class ChessComGame:
    url: str
    pgn: str
    white: str
    black: str
    white_rating: int | None
    black_rating: int | None
    time_class: str
    end_time: int


def _get_json(url: str, retries: int = 3) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < retries - 1:  # Rate limit
                time.sleep(2 ** attempt * 2)
                continue
            if e.code == 404:
                raise LookupError(f"Nicht gefunden: {url}") from e
            raise
    raise RuntimeError(f"Konnte {url} nicht laden")


def archives(username: str) -> list[str]:
    """Liste der Monatsarchiv-URLs eines Spielers (älteste zuerst)."""
    return _get_json(f"{API}/player/{username.lower()}/games/archives")["archives"]


def games_in_archive(archive_url: str) -> list[ChessComGame]:
    out = []
    for g in _get_json(archive_url).get("games", []):
        if g.get("rules", "chess") != "chess" or "pgn" not in g:
            continue  # Varianten (960, Bughouse ...) überspringen
        out.append(
            ChessComGame(
                url=g.get("url", ""),
                pgn=g["pgn"],
                white=g["white"]["username"],
                black=g["black"]["username"],
                white_rating=g["white"].get("rating"),
                black_rating=g["black"].get("rating"),
                time_class=g.get("time_class", ""),
                end_time=g.get("end_time", 0),
            )
        )
    return out


def recent_games(username: str, count: int = 1, month: str | None = None) -> list[ChessComGame]:
    """Die letzten `count` Partien (neueste zuerst). `month` z.B. "2026/11"."""
    urls = archives(username)
    if month:
        urls = [u for u in urls if u.endswith("/" + month)]
        if not urls:
            raise LookupError(f"Kein Archiv für {month}")
    games: list[ChessComGame] = []
    for url in reversed(urls):
        games.extend(sorted(games_in_archive(url), key=lambda g: g.end_time, reverse=True))
        if len(games) >= count:
            break
    return games[:count]


def find_game(username: str, game_url_or_id: str) -> ChessComGame:
    """Partie per Link (https://www.chess.com/game/live/123...) oder ID in den Archiven des Spielers suchen."""
    game_id = game_url_or_id.rstrip("/").split("/")[-1].split("?")[0]
    for url in reversed(archives(username)):
        for g in games_in_archive(url):
            if g.url.rstrip("/").split("/")[-1] == game_id:
                return g
    raise LookupError(f"Partie {game_id} nicht in den Archiven von {username} gefunden")
