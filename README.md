# ChessAnalyse

Chess-Analyse-Bot für chess.com-Partien – nur für privaten Gebrauch und Forschung.

## 📱 Web-App für iPhone & iPad

**https://wassermelone05.github.io/ChessAnalyse/**

In Safari öffnen → Teilen → „Zum Home-Bildschirm“. Benutzernamen eingeben, Partie antippen –
Stockfish rechnet direkt auf dem Gerät. Funktioniert mit jedem öffentlichen chess.com-Profil.
Der Code der Web-App liegt in `docs/` (reines HTML/JavaScript, kein Build nötig).

## Python-Version (Computer)

Der Bot lädt deine Partien über die öffentliche chess.com-API, lässt jede Stellung von
Stockfish bewerten und ordnet jeden Zug in die Kategorien der chess.com Game Review ein:

| Symbol | Kategorie | chess.com | Regel (Verlust an Expected Points ggü. bestem Zug) |
|---|---|---|---|
| !! | Brillant | Brilliant | (fast) bester Zug + echtes Figurenopfer, danach nicht schlechter, kein einfacherer Gewinn vorhanden |
| ! | Großartig | Great | einziger guter Zug: zweitbester Zug ≥ 15 % schlechter |
| ★ | Bester Zug | Best | Stockfishs Top-Zug |
| 👍 | Exzellent | Excellent | ≤ 2 % |
| ✓ | Gut | Good | ≤ 5 % |
| 📖 | Buchzug | Book | bekannte Eröffnungstheorie |
| □ | Erzwungen | Forced | einziger legaler Zug |
| ?! | Ungenauigkeit | Inaccuracy | ≤ 10 % |
| ? | Fehler | Mistake | ≤ 20 % |
| ✗ | Verpasst | Miss | Gegner hat gerade gepatzt und du nutzt es nicht (10–20 % Verlust) |
| ?? | Patzer | Blunder | > 20 % |

Dazu gibt es eine Genauigkeit (Accuracy) pro Spieler.

## Wie nah ist das an chess.com?

chess.com rechnet nicht in Centipawns, sondern in **Expected Points** (Sieg = 1, Remis = ½,
Niederlage = 0) und bewertet jeden Zug danach, wie viel erwartete Punkte er gegenüber dem
besten Zug verliert. Die Schwellen 2 / 5 / 10 / 20 % hat chess.com selbst veröffentlicht –
die übernimmt dieser Bot 1:1.

Nicht öffentlich sind:

* die genaue Umrechnungskurve Bewertung → Gewinnchance (chess.com berücksichtigt z.B. auch
  die Elo). Hier wird die offene Lichess-Kurve genutzt.
* die exakten Regeln für **Brillant / Großartig / Verpasst** – hier nachgebaut mit eigenen
  Heuristiken (Opfer-Erkennung per Static Exchange Evaluation, MultiPV-Abstand).
* die Accuracy-Formel (CAPS2). Hier wird das offene Lichess-Verfahren genutzt.
* Engine-Version und -Tiefe von chess.com.

Erwarte deshalb bei klaren Fällen (Patzer, Fehler, beste Züge) praktisch gleiche Ergebnisse,
bei Grenzfällen und den Sonderkategorien gelegentliche Abweichungen. Alle Schwellen stehen
in `chessanalyse/classify.py` und lassen sich anpassen.

## Installation

```bash
pip install -r requirements.txt      # python-chess
# Stockfish installieren:
#   Linux:  sudo apt install stockfish
#   macOS:  brew install stockfish
#   Windows: https://stockfishchess.org/download/  (Pfad dann mit --engine angeben)
```

## Benutzung

```bash
# letzte Partie eines chess.com-Accounts
python -m chessanalyse chesscom DEINNAME

# die letzten 5 Partien, Ergebnis zusätzlich als JSON und kommentiertes PGN
python -m chessanalyse chesscom DEINNAME --last 5 --json analyse.json --annotate analyse.pgn

# bestimmte Partie per Link
python -m chessanalyse chesscom DEINNAME --game https://www.chess.com/game/live/123456789

# Partien aus einer PGN-Datei (z.B. von chess.com heruntergeladen)
python -m chessanalyse pgn partien.pgn --player DEINNAME

# genauer (langsamer): höhere Tiefe oder feste Zeit pro Stellung
python -m chessanalyse chesscom DEINNAME --depth 22
python -m chessanalyse chesscom DEINNAME --time 1.0
```

Beispielausgabe (Opernpartie Morphy 1858, Sicht von Weiß):

```
    Zug  gespielt  Kategorie       Bewertung  Verlust  Bester Zug / Linie
     ...
    13.  Rxd7      !! Brillant         +5.75     0.0%
    14.  Rd1       ! Großartig         +5.85     0.0%
    15.  Bxd7+     ★ Bester Zug        +7.05     0.0%
    16.  Qb8+      !! Brillant            #1     0.0%
    17.  Rd8#      ★ Bester Zug          1-0     0.0%

                       Morphy  Duke & Count
Genauigkeit             99.8%         83.3%
```

## Als Bibliothek

```python
import chess.pgn, io
from chessanalyse import Analyzer

game = chess.pgn.read_game(io.StringIO(pgn_text))
with Analyzer(depth=18) as an:
    report = an.analyse_game(game)
for m in report.moves:
    print(m.san, m.category.german, f"{m.loss:.1%}")
```

## Tests

```bash
pip install pytest && python -m pytest
```

## Daten & Lizenzen

`chessanalyse/data/openings.tsv` stammt aus
[lichess-org/chess-openings](https://github.com/lichess-org/chess-openings) (Public Domain / CC0).

Die Web-App enthält:
* [Stockfish.js](https://github.com/nmrugg/stockfish.js) 19 (lite, single-threaded) – GPLv3, siehe `docs/vendor/STOCKFISH-COPYING.txt`
* [chess.js](https://github.com/jhlywa/chess.js) – BSD-2-Clause, siehe `docs/vendor/CHESSJS-LICENSE.txt`
* Figuren „cburnett“ von Colin M.L. Burnett (über [lichess](https://github.com/lichess-org/lila)) – CC BY-SA 3.0
