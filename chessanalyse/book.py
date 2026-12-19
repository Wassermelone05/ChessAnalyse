"""Erkennung von Eröffnungs-/Buchzügen anhand der Lichess-Eröffnungstabelle (Public Domain)."""

from __future__ import annotations

import csv
import io
from functools import lru_cache
from importlib import resources

import chess
import chess.pgn


def _epd(board: chess.Board) -> str:
    return board.epd()


@lru_cache(maxsize=1)
def _book() -> dict[str, tuple[str, str]]:
    """EPD jeder Stellung, die in einer bekannten Eröffnungslinie vorkommt -> (ECO, Name)."""
    text = resources.files("chessanalyse.data").joinpath("openings.tsv").read_text("utf-8")
    positions: dict[str, tuple[str, str]] = {}
    for row in csv.DictReader(io.StringIO(text), delimiter="\t"):
        game = chess.pgn.read_game(io.StringIO(row["pgn"]))
        if game is None:
            continue
        board = game.board()
        for move in game.mainline_moves():
            board.push(move)
            key = _epd(board)
            # tiefere/spezifischere Linien überschreiben den Namen nicht, wenn schon gesetzt
            positions.setdefault(key, (row["eco"], row["name"]))
        # Endstellung der Linie bekommt immer den genauesten Namen
        positions[_epd(board)] = (row["eco"], row["name"])
    return positions


def is_book_position(board: chess.Board) -> bool:
    return _epd(board) in _book()


def opening_name(board: chess.Board) -> tuple[str, str] | None:
    return _book().get(_epd(board))
