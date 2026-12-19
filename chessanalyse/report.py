"""Ausgabe: Textreport, JSON und annotiertes PGN."""

from __future__ import annotations

import io
import json

import chess
import chess.pgn

from .analyzer import GameReport
from .classify import Category

SUMMARY_ORDER = [
    Category.BRILLIANT, Category.GREAT, Category.BEST, Category.EXCELLENT, Category.GOOD, Category.BOOK,
    Category.FORCED, Category.INACCURACY, Category.MISTAKE, Category.MISS, Category.BLUNDER,
]


def text_report(r: GameReport, only_player: str | None = None) -> str:
    h = r.headers
    out = io.StringIO()
    w, b = h.get("White", "Weiß"), h.get("Black", "Schwarz")
    out.write(f"{w} ({h.get('WhiteElo', '?')}) – {b} ({h.get('BlackElo', '?')})   {h.get('Result', '')}\n")
    if h.get("Link") or h.get("Site"):
        out.write(f"{h.get('Link') or h.get('Site')}\n")
    if r.opening:
        out.write(f"Eröffnung: {r.opening[0]} {r.opening[1]}\n")
    out.write("\n")

    focus = None
    if only_player:
        if only_player.lower() == w.lower():
            focus = chess.WHITE
        elif only_player.lower() == b.lower():
            focus = chess.BLACK

    out.write(f"{'Zug':>7}  {'gespielt':<9} {'Kategorie':<15} {'Bewertung':>9}  {'Verlust':>7}  Bester Zug / Linie\n")
    out.write("-" * 90 + "\n")
    for m in r.moves:
        if focus is not None and m.color != focus:
            continue
        num = f"{m.move_number}." if m.color == chess.WHITE else f"{m.move_number}..."
        cat = f"{m.category.symbol} {m.category.german}"
        line = ""
        if m.category not in (Category.BEST, Category.BOOK, Category.FORCED, Category.BRILLIANT, Category.GREAT) \
                and m.best_san:
            line = f"{m.best_san}   ({' '.join(m.best_line)})"
        out.write(f"{num:>7}  {m.san:<9} {cat:<15} {m.eval_after:>9}  {m.loss * 100:6.1f}%  {line}\n")

    out.write("\n")
    out.write(f"{'':<15}{w[:14]:>14}{b[:14]:>14}\n")
    out.write(f"{'Genauigkeit':<15}{r.accuracy(chess.WHITE):>13.1f}%{r.accuracy(chess.BLACK):>13.1f}%\n")
    cw, cb = r.counts(chess.WHITE), r.counts(chess.BLACK)
    for c in SUMMARY_ORDER:
        if cw[c] or cb[c]:
            out.write(f"{c.symbol + ' ' + c.german:<15}{cw[c]:>14}{cb[c]:>14}\n")
    return out.getvalue()


def to_dict(r: GameReport) -> dict:
    return {
        "headers": r.headers,
        "opening": {"eco": r.opening[0], "name": r.opening[1]} if r.opening else None,
        "accuracy": {"white": round(r.accuracy(chess.WHITE), 1), "black": round(r.accuracy(chess.BLACK), 1)},
        "counts": {
            "white": {c.chesscom: n for c, n in r.counts(chess.WHITE).items()},
            "black": {c.chesscom: n for c, n in r.counts(chess.BLACK).items()},
        },
        "moves": [
            {
                "ply": m.ply, "color": "white" if m.color else "black", "san": m.san, "uci": m.uci,
                "category": m.category.chesscom, "category_de": m.category.german,
                "expected_points_before": round(m.ep_before, 4), "expected_points_after": round(m.ep_after, 4),
                "expected_points_loss": round(m.loss, 4), "accuracy": round(m.accuracy, 1),
                "eval_after": m.eval_after, "best": m.best_san, "best_line": m.best_line,
            }
            for m in r.moves
        ],
    }


def to_json(r: GameReport) -> str:
    return json.dumps(to_dict(r), ensure_ascii=False, indent=2)


def annotated_pgn(r: GameReport, original: chess.pgn.Game) -> str:
    game = chess.pgn.Game()
    for k, v in original.headers.items():
        game.headers[k] = v
    node = game
    board = original.board()
    for m in r.moves:
        move = chess.Move.from_uci(m.uci)
        node = node.add_variation(move)
        if m.category.nag:
            node.nags.add(m.category.nag)
        comment = f"{m.category.german} ({m.category.chesscom}) [{m.eval_after}]"
        if m.category not in (Category.BEST, Category.BOOK, Category.FORCED, Category.BRILLIANT, Category.GREAT) \
                and m.best_san:
            comment += f" Besser: {m.best_san}"
        node.comment = comment
        board.push(move)
    return str(game) + "\n"
