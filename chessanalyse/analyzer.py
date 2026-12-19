"""Partieanalyse mit Stockfish und Einordnung jedes Zuges in chess.com-artige Kategorien."""

from __future__ import annotations

import io
import shutil
from dataclasses import dataclass, field
from statistics import pstdev

import chess
import chess.engine
import chess.pgn

from . import book, classify
from .classify import Category
from .winprob import move_accuracy, score_to_expected_points


@dataclass
class Line:
    move: chess.Move
    score: chess.engine.PovScore
    pv: list[chess.Move]


@dataclass
class MoveReport:
    ply: int                      # 1-basiert
    color: chess.Color
    san: str
    uci: str
    category: Category
    ep_before: float              # erwartete Punkte vor dem Zug (bei bestem Spiel), Sicht des Ziehenden
    ep_after: float               # erwartete Punkte nach dem gespielten Zug
    loss: float                   # ep_before - ep_after (>= 0)
    accuracy: float
    eval_after: str               # Engine-Bewertung nach dem Zug, aus Weiß-Sicht (z.B. "+0.35", "#-3")
    best_san: str | None
    best_line: list[str] = field(default_factory=list)

    @property
    def move_number(self) -> int:
        return (self.ply + 1) // 2


@dataclass
class GameReport:
    headers: dict[str, str]
    moves: list[MoveReport]
    opening: tuple[str, str] | None

    def player_moves(self, color: chess.Color) -> list[MoveReport]:
        return [m for m in self.moves if m.color == color]

    def counts(self, color: chess.Color) -> dict[Category, int]:
        out = {c: 0 for c in Category}
        for m in self.player_moves(color):
            out[m.category] += 1
        return out

    def accuracy(self, color: chess.Color) -> float:
        return game_accuracy(self.moves, color)


def find_stockfish() -> str:
    for name in ("stockfish", "/usr/games/stockfish", "/usr/local/bin/stockfish", "/opt/homebrew/bin/stockfish"):
        path = shutil.which(name)
        if path:
            return path
    raise FileNotFoundError(
        "Stockfish nicht gefunden. Installieren (z.B. `apt install stockfish`, `brew install stockfish` "
        "oder https://stockfishchess.org/download/) oder Pfad mit --engine angeben."
    )


def _fmt_score(score: chess.engine.PovScore) -> str:
    w = score.white()
    if w.is_mate():
        m = w.mate()
        return f"#{m}" if m is not None else "#"
    return f"{w.score() / 100:+.2f}"


def _is_mate_for(score: chess.engine.PovScore, color: chess.Color) -> bool:
    pov = score.pov(color)
    return pov.is_mate() and pov > chess.engine.Cp(0)


class Analyzer:
    def __init__(self, engine_path: str | None = None, depth: int = 18, threads: int = 2, hash_mb: int = 256,
                 time_per_move: float | None = None):
        self.engine = chess.engine.SimpleEngine.popen_uci(engine_path or find_stockfish())
        self.engine.configure({"Threads": threads, "Hash": hash_mb})
        self.limit = chess.engine.Limit(time=time_per_move) if time_per_move else chess.engine.Limit(depth=depth)

    def close(self) -> None:
        self.engine.quit()

    def __enter__(self) -> "Analyzer":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ---------------------------------------------------------------------

    def _lines(self, board: chess.Board, multipv: int = 2) -> list[Line]:
        if board.is_game_over(claim_draw=False):
            return []
        n = min(multipv, board.legal_moves.count())
        infos = self.engine.analyse(board, self.limit, multipv=n)
        lines = []
        for info in infos:
            pv = info.get("pv") or []
            if pv:
                lines.append(Line(pv[0], info["score"], pv))
        return lines

    @staticmethod
    def _terminal_ep(board: chess.Board, color: chess.Color) -> float:
        outcome = board.outcome(claim_draw=False)
        if outcome is None or outcome.winner is None:
            return 0.5
        return 1.0 if outcome.winner == color else 0.0

    def analyse_game(self, game: chess.pgn.Game, progress=None) -> GameReport:
        board = game.board()
        moves = list(game.mainline_moves())

        # 1) jede Stellung einmal bewerten (inkl. Stellung nach dem letzten Zug)
        positions: list[list[Line]] = []
        b = board.copy()
        for i in range(len(moves) + 1):
            positions.append(self._lines(b))
            if progress:
                progress(i, len(moves))
            if i < len(moves):
                b.push(moves[i])

        # 2) Züge klassifizieren
        reports: list[MoveReport] = []
        in_book = True
        opening = None
        b = board.copy()
        for i, move in enumerate(moves):
            color = b.turn
            before, after = positions[i], positions[i + 1]
            san = b.san(move)
            b_before = b.copy()
            b.push(move)

            best = before[0] if before else None
            ep_best = score_to_expected_points(best.score, color) if best else 0.5
            if after:
                ep_after = score_to_expected_points(after[0].score, color)
                eval_after = _fmt_score(after[0].score)
            else:  # Partie ist nach diesem Zug zu Ende (Matt/Patt/...)
                ep_after = self._terminal_ep(b, color)
                eval_after = b.result(claim_draw=False)
            # Spielt man den Engine-Zug, gibt es per Definition keinen Verlust
            is_top = best is not None and move == best.move
            loss = 0.0 if is_top else max(0.0, ep_best - ep_after)

            # Buchphase: nur solange alle bisherigen Züge Theorie waren
            if in_book and book.is_book_position(b):
                category = Category.BOOK
                opening = book.opening_name(b) or opening
            else:
                in_book = False
                category = self._categorise(b_before, move, before, color, ep_best, ep_after, loss, is_top, reports)

            best_san = None
            best_line: list[str] = []
            if best is not None:
                best_san = b_before.san(best.move)
                tmp = b_before.copy()
                for mv in best.pv[:6]:
                    best_line.append(tmp.san(mv))
                    tmp.push(mv)

            reports.append(MoveReport(
                ply=i + 1, color=color, san=san, uci=move.uci(), category=category,
                ep_before=ep_best, ep_after=ep_after, loss=loss,
                accuracy=100.0 if category in (Category.BOOK, Category.FORCED) or is_top
                else move_accuracy(ep_best, ep_after),
                eval_after=eval_after, best_san=best_san, best_line=best_line,
            ))

        return GameReport(headers=dict(game.headers), moves=reports, opening=opening)

    @staticmethod
    def _categorise(b_before: chess.Board, move: chess.Move, before: list[Line], color: chess.Color,
                    ep_best: float, ep_after: float, loss: float, is_top: bool,
                    history: list[MoveReport]) -> Category:
        if b_before.legal_moves.count() == 1:
            return Category.FORCED

        # Verpasst: Gegner hat gerade klar danebengegriffen und wir nutzen es nicht
        prev = history[-1] if history else None
        if prev is not None and prev.loss >= classify.MISS_OPP_LOSS \
                and classify.MISS_OWN_LOSS <= loss <= classify.MISTAKE_MAX:
            return Category.MISS

        base = Category.BEST if is_top else classify.by_loss(loss)
        if base not in (Category.BEST, Category.EXCELLENT):
            return base

        second = before[1] if len(before) >= 2 else None
        ep_second = score_to_expected_points(second.score, color) if second else 0.0
        best_is_mate = bool(before) and _is_mate_for(before[0].score, color)
        second_is_mate = second is not None and _is_mate_for(second.score, color)

        # Brillant: (nahezu) bester Zug, der echtes Material opfert, ohne danach schlecht zu stehen,
        # und ohne den es keinen ebenso klaren Gewinn gegeben hätte
        if loss <= classify.BRILLIANT_MAX_LOSS and ep_after >= classify.BRILLIANT_MIN_AFTER \
                and (ep_second <= classify.BRILLIANT_MAX_SECOND or (best_is_mate and not second_is_mate)) \
                and classify.sacrificed_material(b_before, move) > 0:
            return Category.BRILLIANT

        # Großartig: einziger guter Zug (zweitbester deutlich schlechter), keine simple Rücknahme,
        # kein Matt-in-1 und keine Stellung, die auch mit dem zweitbesten Zug klar gewonnen wäre
        b_after = b_before.copy(stack=False)
        b_after.push(move)
        if is_top and second is not None and not b_after.is_checkmate() \
                and not classify.is_recapture(b_before, move) \
                and ep_best - ep_second >= classify.GREAT_GAP and ep_second <= classify.GREAT_MAX_SECOND:
            return Category.GREAT

        return base


def game_accuracy(moves: list[MoveReport], color: chess.Color) -> float:
    """Gesamtgenauigkeit (Lichess-Verfahren: Mittel aus volatilitätsgewichtetem und harmonischem Mittel)."""
    if not moves:
        return 100.0
    # Gewinnwahrscheinlichkeiten aus Weiß-Sicht über die ganze Partie
    wins = [0.5] + [m.ep_after if m.color == chess.WHITE else 1 - m.ep_after for m in moves]
    window = max(2, min(8, len(moves) // 10))
    weights = []
    for i in range(len(moves)):
        lo = max(0, min(i, len(wins) - window))
        seg = wins[lo:lo + window]
        weights.append(max(0.5, min(12.0, pstdev(seg) * 100)))
    own = [(m.accuracy, w) for m, w in zip(moves, weights) if m.color == color]
    if not own:
        return 100.0
    weighted = sum(a * w for a, w in own) / sum(w for _, w in own)
    harmonic = len(own) / sum(1 / max(a, 1e-3) for a, _ in own)
    return (weighted + harmonic) / 2


def read_games(pgn_text: str):
    stream = io.StringIO(pgn_text)
    while (g := chess.pgn.read_game(stream)) is not None:
        yield g
