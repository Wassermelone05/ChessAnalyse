from chessanalyse import chesscom

ARCHIVES = {"archives": ["https://api.chess.com/pub/player/me/games/2026/11",
                         "https://api.chess.com/pub/player/me/games/2026/12"]}
PGN = '[White "me"]\n[Black "you"]\n[Result "1-0"]\n\n1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0\n'


def game(gid, end, rules="chess"):
    return {"url": f"https://www.chess.com/game/live/{gid}", "pgn": PGN, "rules": rules, "end_time": end,
            "time_class": "blitz", "white": {"username": "me", "rating": 1200},
            "black": {"username": "you", "rating": 1180}}


DATA = {
    ARCHIVES["archives"][0]: {"games": [game(1, 100), game(2, 200)]},
    ARCHIVES["archives"][1]: {"games": [game(3, 300), game(4, 400, rules="chess960")]},
}


def fake_get(url, retries=3):
    return ARCHIVES if url.endswith("/archives") else DATA[url]


def test_recent_games(monkeypatch):
    monkeypatch.setattr(chesscom, "_get_json", fake_get)
    games = chesscom.recent_games("me", 2)
    assert [g.url[-1] for g in games] == ["3", "2"]  # neueste zuerst, 960 übersprungen


def test_find_game(monkeypatch):
    monkeypatch.setattr(chesscom, "_get_json", fake_get)
    assert chesscom.find_game("me", "https://www.chess.com/game/live/1").end_time == 100
