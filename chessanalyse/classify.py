"""Zug-Kategorien nach dem Vorbild der chess.com Game Review.

chess.com veröffentlicht die Grundidee (Verlust an "Expected Points" gegenüber
dem besten Zug), aber nicht den exakten Code. Die Schwellen unten entsprechen
den von chess.com im Hilfe-Artikel "How are moves classified?" genannten Werten;
die Sonderkategorien (Brillant, Großartig, Verpasst) sind eine Nachbildung der
dort beschriebenen Regeln mit eigenen Heuristiken.
"""

from __future__ import annotations

from enum import Enum

import chess


class Category(Enum):
    # value = (deutscher Name, chess.com-Name, Symbol, PGN-NAG oder None)
    BRILLIANT = ("Brillant", "Brilliant", "!!", 3)
    GREAT = ("Großartig", "Great", "!", 1)
    BEST = ("Bester Zug", "Best", "★", None)
    EXCELLENT = ("Exzellent", "Excellent", "👍", None)
    GOOD = ("Gut", "Good", "✓", None)
    BOOK = ("Buchzug", "Book", "📖", None)
    FORCED = ("Erzwungen", "Forced", "□", 7)
    INACCURACY = ("Ungenauigkeit", "Inaccuracy", "?!", 6)
    MISTAKE = ("Fehler", "Mistake", "?", 2)
    MISS = ("Verpasst", "Miss", "✗", 2)
    BLUNDER = ("Patzer", "Blunder", "??", 4)

    @property
    def german(self) -> str:
        return self.value[0]

    @property
    def chesscom(self) -> str:
        return self.value[1]

    @property
    def symbol(self) -> str:
        return self.value[2]

    @property
    def nag(self) -> int | None:
        return self.value[3]


# Grenzen für den Expected-Points-Verlust (0.0 .. 1.0) laut chess.com
EXCELLENT_MAX = 0.02
GOOD_MAX = 0.05
INACCURACY_MAX = 0.10
MISTAKE_MAX = 0.20

# Sonderkategorien (eigene, an chess.com angelehnte Heuristiken)
GREAT_GAP = 0.15            # bester Zug ist mind. so viel besser als der zweitbeste -> "einziger Zug"
GREAT_MAX_SECOND = 0.85     # ... und mit dem zweitbesten Zug stünde man nicht mehr klar auf Gewinn
BRILLIANT_MAX_LOSS = EXCELLENT_MAX
BRILLIANT_MIN_AFTER = 0.45  # nach dem Opfer darf man nicht schlecht stehen
BRILLIANT_MAX_SECOND = 0.95 # gewinnt man auch ohne Opfer locker, gibt es kein "!!" (außer das Opfer erzwingt Matt)
SACRIFICE_MIN = 2           # Netto-Materialeinsatz in Bauerneinheiten
MISS_OPP_LOSS = 0.10        # Gegner hat mind. einen "Fehler" gemacht ...
MISS_OWN_LOSS = 0.10        # ... und wir haben die Chance mind. so deutlich liegen lassen

PIECE_VALUE = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}


def by_loss(loss: float) -> Category:
    """Grundkategorie nur aus dem Expected-Points-Verlust."""
    if loss <= EXCELLENT_MAX:
        return Category.EXCELLENT
    if loss <= GOOD_MAX:
        return Category.GOOD
    if loss <= INACCURACY_MAX:
        return Category.INACCURACY
    if loss <= MISTAKE_MAX:
        return Category.MISTAKE
    return Category.BLUNDER


# --- Material- / Opfer-Erkennung ------------------------------------------------

def _see(board: chess.Board, square: chess.Square) -> int:
    """Static Exchange Evaluation: Materialgewinn der Seite am Zug durch Abtausch auf `square`.

    Nutzt echte legale Züge, berücksichtigt also Fesselungen und Röntgenangriffe.
    """
    target = board.piece_at(square)
    if target is None:
        return 0
    captures = [m for m in board.legal_moves if m.to_square == square]
    if not captures:
        return 0
    # mit der billigsten Figur schlagen
    move = min(captures, key=lambda m: PIECE_VALUE[board.piece_type_at(m.from_square)])
    gain = PIECE_VALUE[target.piece_type]
    if move.promotion:
        gain += PIECE_VALUE[move.promotion] - 1
    board.push(move)
    try:
        return max(0, gain - _see(board, square))
    finally:
        board.pop()


def sacrificed_material(board_before: chess.Board, move: chess.Move) -> int:
    """Wie viel Material (Bauerneinheiten) bietet `move` netto an?

    0 = kein Opfer. Geprüft wird, ob der Gegner nach dem Zug irgendeine eigene
    Leichtfigur oder größer per Abtausch gewinnbringend schlagen kann, abzüglich
    dessen, was der Zug selbst gerade geschlagen hat.
    """
    me = board_before.turn
    captured = board_before.piece_at(move.to_square)
    gained_now = PIECE_VALUE[captured.piece_type] if captured else 0
    if board_before.is_en_passant(move):
        gained_now = 1

    after = board_before.copy(stack=False)
    after.push(move)
    if after.is_checkmate():
        return 0

    worst = 0
    for sq, piece in after.piece_map().items():
        if piece.color != me or PIECE_VALUE[piece.piece_type] < 3:
            continue
        if not after.is_attacked_by(not me, sq):
            continue
        worst = max(worst, _see(after, sq))
    net = worst - gained_now
    return net if net >= SACRIFICE_MIN else 0


def is_recapture(board_before: chess.Board, move: chess.Move) -> bool:
    """Schlägt der Zug auf dem Feld zurück, auf dem der Gegner gerade geschlagen hat?"""
    if not board_before.move_stack:
        return False
    last = board_before.peek()
    if move.to_square != last.to_square:
        return False
    prev = board_before.copy()
    prev.pop()
    return prev.is_capture(last)
