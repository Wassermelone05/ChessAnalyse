"""Kommandozeile.

Beispiele:
    python -m chessanalyse chesscom MEINNAME            # letzte Partie analysieren
    python -m chessanalyse chesscom MEINNAME --last 5
    python -m chessanalyse chesscom MEINNAME --game https://www.chess.com/game/live/123456789
    python -m chessanalyse pgn partie.pgn --player MEINNAME --json out.json --annotate out.pgn
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

import chess.pgn

from . import chesscom, report
from .analyzer import Analyzer, read_games


def _progress(i: int, n: int) -> None:
    if not sys.stderr.isatty():
        return
    print(f"\r  Analysiere Stellung {i}/{n} ...", end="", file=sys.stderr, flush=True)
    if i == n:
        print("\r" + " " * 40 + "\r", end="", file=sys.stderr, flush=True)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="chessanalyse", description="Schachpartien analysieren und Züge wie bei chess.com einstufen.")
    sub = p.add_subparsers(dest="source", required=True)

    pc = sub.add_parser("chesscom", help="Partien eines chess.com-Spielers laden")
    pc.add_argument("username")
    pc.add_argument("--last", type=int, default=1, help="Anzahl der letzten Partien (Standard: 1)")
    pc.add_argument("--month", help="nur aus diesem Monat, Format JJJJ/MM")
    pc.add_argument("--game", help="bestimmte Partie (Link oder ID)")

    pp = sub.add_parser("pgn", help="PGN-Datei analysieren (auch mehrere Partien)")
    pp.add_argument("file", type=Path)
    pp.add_argument("--player", help="nur die Züge dieses Spielers im Report zeigen")

    for sp in (pc, pp):
        sp.add_argument("--depth", type=int, default=18, help="Suchtiefe von Stockfish (Standard: 18)")
        sp.add_argument("--time", type=float, help="statt Tiefe: Sekunden pro Stellung")
        sp.add_argument("--threads", type=int, default=2)
        sp.add_argument("--engine", help="Pfad zur Stockfish-Binary")
        sp.add_argument("--json", type=Path, help="Ergebnis als JSON speichern")
        sp.add_argument("--annotate", type=Path, help="kommentiertes PGN speichern")

    a = p.parse_args(argv)

    if a.source == "chesscom":
        if a.game:
            cg = [chesscom.find_game(a.username, a.game)]
        else:
            cg = chesscom.recent_games(a.username, a.last, a.month)
        games = [chess.pgn.read_game(io.StringIO(g.pgn)) for g in cg]
        focus = a.username
    else:
        games = list(read_games(a.file.read_text(encoding="utf-8")))
        focus = a.player

    if not games:
        print("Keine Partien gefunden.", file=sys.stderr)
        return 1

    results, pgns = [], []
    with Analyzer(a.engine, depth=a.depth, threads=a.threads, time_per_move=a.time) as an:
        for n, game in enumerate(games, 1):
            if len(games) > 1:
                print(f"=== Partie {n}/{len(games)} ===")
            r = an.analyse_game(game, progress=_progress)
            print(report.text_report(r, focus))
            results.append(report.to_dict(r))
            pgns.append(report.annotated_pgn(r, game))

    if a.json:
        a.json.write_text(json.dumps(results if len(results) > 1 else results[0], ensure_ascii=False, indent=2), encoding="utf-8")
    if a.annotate:
        a.annotate.write_text("\n".join(pgns), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
