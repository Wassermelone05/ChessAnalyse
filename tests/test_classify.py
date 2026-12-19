import chess

from chessanalyse import book, classify
from chessanalyse.classify import Category
from chessanalyse.winprob import cp_to_expected_points, move_accuracy


def test_thresholds():
    assert classify.by_loss(0.0) is Category.EXCELLENT
    assert classify.by_loss(0.03) is Category.GOOD
    assert classify.by_loss(0.07) is Category.INACCURACY
    assert classify.by_loss(0.15) is Category.MISTAKE
    assert classify.by_loss(0.35) is Category.BLUNDER


def test_expected_points_curve():
    assert abs(cp_to_expected_points(0) - 0.5) < 1e-9
    assert cp_to_expected_points(300) > 0.7
    assert cp_to_expected_points(-300) < 0.3
    assert move_accuracy(0.6, 0.6) > 99.9
    assert move_accuracy(0.8, 0.3) < 15


def test_queen_sacrifice_detected():
    # Opernpartie vor 16.Qb8+: die Dame hängt nach dem Zug am Springer d7
    board = chess.Board("4kb1r/p2n1ppp/4q3/4p1B1/4P3/1Q6/PPP2PPP/2KR4 w k - 0 16")
    assert classify.sacrificed_material(board, chess.Move.from_uci("b3b8")) >= 2


def test_equal_trade_is_no_sacrifice():
    board = chess.Board()
    for uci in ["e2e4", "d7d5"]:
        board.push_uci(uci)
    assert classify.sacrificed_material(board, chess.Move.from_uci("e4d5")) == 0


def test_book_detection():
    board = chess.Board()
    board.push_san("e4")
    board.push_san("e5")
    assert book.is_book_position(board)
    board.push_san("Qh5")
    board.push_san("Ke7")
    assert not book.is_book_position(board)
