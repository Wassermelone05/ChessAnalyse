"""Umrechnung Engine-Bewertung -> Gewinnwahrscheinlichkeit / Expected Points.

chess.com klassifiziert Züge nicht nach Centipawns, sondern nach dem Verlust an
"Expected Points" (erwartete Punkte: Sieg = 1, Remis = 0.5, Niederlage = 0).
Die genaue chess.com-Kurve ist nicht öffentlich; wir nutzen die offen
dokumentierte Lichess-Kurve, die sehr ähnlich verläuft.
"""

from __future__ import annotations

import math

import chess.engine

# Lichess: https://github.com/lichess-org/lila/blob/master/modules/analyse/src/main/WinPercent.scala
_K = 0.00368208
_MATE_CP = 10_000


def cp_to_expected_points(cp: float) -> float:
    """Centipawns (aus Sicht des Spielers) -> erwartete Punkte in [0, 1]."""
    cp = max(-1000.0, min(1000.0, cp))
    return 1.0 / (1.0 + math.exp(-_K * cp))


def score_to_expected_points(score: chess.engine.PovScore, color: chess.Color) -> float:
    """Engine-Score aus Sicht von `color` -> erwartete Punkte."""
    pov = score.pov(color)
    mate = pov.mate()
    if mate is not None:
        # Matt für uns -> 1.0, Matt gegen uns -> 0.0
        return 1.0 if pov > chess.engine.Cp(0) else 0.0
    return cp_to_expected_points(pov.score(mate_score=_MATE_CP))


def move_accuracy(ep_before: float, ep_after: float) -> float:
    """Genauigkeit eines einzelnen Zuges in Prozent (Lichess-Formel, CAPS-ähnlich)."""
    diff = max(0.0, (ep_before - ep_after) * 100.0)
    acc = 103.1668 * math.exp(-0.04354 * diff) - 3.1669
    return max(0.0, min(100.0, acc))
