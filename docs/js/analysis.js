// Zugbewertung im Stil der chess.com Game Review – JavaScript-Port von chessanalyse/ (Python).
// Gleiche Regeln und Schwellen wie chessanalyse/classify.py und chessanalyse/analyzer.py.

import { Chess } from "../vendor/chess.js";

export const CATEGORIES = {
  brilliant:  { de: "Brillant",      sym: "!!", color: "#26c2a3" },
  great:      { de: "Großartig",     sym: "!",  color: "#5b8bb0" },
  best:       { de: "Bester Zug",    sym: "★",  color: "#81b64c" },
  excellent:  { de: "Exzellent",     sym: "👍", color: "#81b64c" },
  good:       { de: "Gut",           sym: "✓",  color: "#95b776" },
  book:       { de: "Buchzug",       sym: "📖", color: "#a88764" },
  forced:     { de: "Erzwungen",     sym: "□",  color: "#97af8b" },
  inaccuracy: { de: "Ungenauigkeit", sym: "?!", color: "#f0c15c" },
  mistake:    { de: "Fehler",        sym: "?",  color: "#e6912c" },
  miss:       { de: "Verpasst",      sym: "✗",  color: "#ee6b55" },
  blunder:    { de: "Patzer",        sym: "??", color: "#ca3431" },
};
export const SUMMARY_ORDER = ["brilliant", "great", "best", "excellent", "good", "book", "forced",
  "inaccuracy", "mistake", "miss", "blunder"];

// Schwellen (Verlust an Expected Points, 0..1) – siehe chessanalyse/classify.py
const EXCELLENT_MAX = 0.02, GOOD_MAX = 0.05, INACCURACY_MAX = 0.10, MISTAKE_MAX = 0.20;
const GREAT_GAP = 0.15, GREAT_MAX_SECOND = 0.85;
const BRILLIANT_MAX_LOSS = EXCELLENT_MAX, BRILLIANT_MIN_AFTER = 0.45, BRILLIANT_MAX_SECOND = 0.95;
const SACRIFICE_MIN = 2, MISS_OPP_LOSS = 0.10, MISS_OWN_LOSS = 0.10;
const VALUE = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 };

// ---------------------------------------------------------------- Gewinnwahrscheinlichkeit

export function cpToEp(cp) {
  cp = Math.max(-1000, Math.min(1000, cp));
  return 1 / (1 + Math.exp(-0.00368208 * cp));
}

// score: {cp} oder {mate} aus Sicht der Seite am Zug (UCI-Konvention)
function epForMover(score, stmIsMover) {
  let ep;
  if (score.mate !== undefined) ep = score.mate > 0 ? 1 : 0;
  else ep = cpToEp(score.cp);
  return stmIsMover ? ep : 1 - ep;
}

function isMateForMover(score, stmIsMover) {
  if (score.mate === undefined) return false;
  return stmIsMover ? score.mate > 0 : score.mate < 0;
}

export function moveAccuracy(before, after) {
  const diff = Math.max(0, (before - after) * 100);
  return Math.max(0, Math.min(100, 103.1668 * Math.exp(-0.04354 * diff) - 3.1669));
}

function byLoss(loss) {
  if (loss <= EXCELLENT_MAX) return "excellent";
  if (loss <= GOOD_MAX) return "good";
  if (loss <= INACCURACY_MAX) return "inaccuracy";
  if (loss <= MISTAKE_MAX) return "mistake";
  return "blunder";
}

// ---------------------------------------------------------------- Opfer-Erkennung

function see(chess, square) {
  const target = chess.get(square);
  if (!target) return 0;
  const caps = chess.moves({ verbose: true }).filter(m => m.to === square);
  if (!caps.length) return 0;
  const m = caps.reduce((a, b) => (VALUE[a.piece] <= VALUE[b.piece] ? a : b));
  let gain = VALUE[target.type];
  if (m.promotion) gain += VALUE[m.promotion] - 1;
  chess.move({ from: m.from, to: m.to, promotion: m.promotion });
  const reply = see(chess, square);
  chess.undo();
  return Math.max(0, gain - reply);
}

function sacrificedMaterial(fenBefore, mv) {
  const me = mv.color;
  const gainedNow = mv.captured ? VALUE[mv.captured] : 0;
  const after = new Chess(mv.after);
  if (after.isCheckmate()) return 0;
  let worst = 0;
  const opp = me === "w" ? "b" : "w";
  for (const row of after.board()) {
    for (const sq of row) {
      if (!sq || sq.color !== me || VALUE[sq.type] < 3) continue;
      if (!after.isAttacked(sq.square, opp)) continue;
      worst = Math.max(worst, see(after, sq.square));
    }
  }
  const net = worst - gainedNow;
  return net >= SACRIFICE_MIN ? net : 0;
}

function isRecapture(prev, mv) {
  return !!prev && !!prev.captured && prev.to === mv.to;
}

// ---------------------------------------------------------------- Buchzüge

let bookPromise = null;
export function loadBook(url = "openings.json") {
  if (!bookPromise) bookPromise = fetch(url).then(r => r.json());
  return bookPromise;
}
const bookKey = fen => fen.split(" ").slice(0, 3).join(" ");

// ---------------------------------------------------------------- Analyse

function isTerminal(fen) {
  const c = new Chess(fen);
  return c.isCheckmate() || c.isStalemate() || c.isInsufficientMaterial();
}

function fmtEval(score, stmIsWhite) {
  const sign = stmIsWhite ? 1 : -1;
  if (score.mate !== undefined) return `#${score.mate * sign}`;
  const v = (score.cp * sign) / 100;
  return (v >= 0 ? "+" : "") + v.toFixed(2);
}

function uciToSanLine(fen, pv, max = 6) {
  const c = new Chess(fen);
  const out = [];
  for (const u of pv.slice(0, max)) {
    try {
      out.push(c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] }).san);
    } catch { break; }
  }
  return out;
}

export function parsePgn(pgn) {
  const game = new Chess();
  game.loadPgn(pgn);
  const headers = game.getHeaders ? game.getHeaders() : game.header();
  return { headers, moves: game.history({ verbose: true }) };
}

/**
 * Analysiert eine Partie.
 * @param {string} pgn
 * @param {import('./engine.js').Engine} engine
 * @param {{depth:number, onProgress?:(i:number,n:number)=>void, signal?:{aborted:boolean}}} opts
 */
export async function analyseGame(pgn, engine, opts) {
  const { headers, moves } = parsePgn(pgn);
  const book = await loadBook();
  const n = moves.length;

  // 1) alle Stellungen bewerten
  const positions = [];
  for (let i = 0; i <= n; i++) {
    if (opts.signal?.aborted) throw new Error("abgebrochen");
    const fen = i < n ? moves[i].before : moves[n - 1].after;
    if (n === 0 || isTerminal(fen)) positions.push([]);
    else {
      const legal = new Chess(fen).moves().length;
      positions.push(await engine.analyse(fen, { depth: opts.depth, multipv: Math.min(2, legal) }));
    }
    opts.onProgress?.(i + 1, n + 1);
  }

  // 2) klassifizieren
  const reports = [];
  let inBook = true, opening = null;
  for (let i = 0; i < n; i++) {
    const mv = moves[i];
    const before = positions[i], after = positions[i + 1];
    const best = before[0];
    // vor dem Zug ist der Ziehende am Zug, danach der Gegner
    const epBest = best ? epForMover(best.score, true) : 0.5;
    let epAfter, evalAfter;
    if (after.length) {
      epAfter = epForMover(after[0].score, false);
      evalAfter = fmtEval(after[0].score, mv.color === "b");
    } else {
      const c = new Chess(mv.after);
      epAfter = c.isCheckmate() ? 1 : 0.5;
      evalAfter = c.isCheckmate() ? (mv.color === "w" ? "1-0" : "0-1") : "½-½";
    }
    const isTop = !!best && best.pv[0] === mv.lan;
    const loss = isTop ? 0 : Math.max(0, epBest - epAfter);

    let category;
    const key = bookKey(mv.after);
    if (inBook && key in book.positions) {
      category = "book";
      opening = book.names[book.positions[key]];
    } else {
      inBook = false;
      category = categorise(mv, before, epBest, epAfter, loss, isTop, reports, moves[i - 1]);
    }

    reports.push({
      ply: i + 1, color: mv.color, san: mv.san, from: mv.from, to: mv.to, lan: mv.lan,
      fenBefore: mv.before, fenAfter: mv.after, category, epBefore: epBest, epAfter, loss,
      accuracy: category === "book" || category === "forced" || isTop ? 100 : moveAccuracy(epBest, epAfter),
      evalAfter, whiteEp: mv.color === "w" ? epAfter : 1 - epAfter,
      best: best ? { from: best.pv[0].slice(0, 2), to: best.pv[0].slice(2, 4),
        san: uciToSanLine(mv.before, best.pv, 1)[0], line: uciToSanLine(mv.before, best.pv) } : null,
    });
  }

  return {
    headers, moves: reports, opening,
    accuracy: { w: gameAccuracy(reports, "w"), b: gameAccuracy(reports, "b") },
    counts: { w: countBy(reports, "w"), b: countBy(reports, "b") },
  };
}

function categorise(mv, before, epBest, epAfter, loss, isTop, history, prevMove) {
  if (new Chess(mv.before).moves().length === 1) return "forced";

  const prev = history[history.length - 1];
  if (prev && prev.loss >= MISS_OPP_LOSS && loss >= MISS_OWN_LOSS && loss <= MISTAKE_MAX) return "miss";

  const base = isTop ? "best" : byLoss(loss);
  if (base !== "best" && base !== "excellent") return base;

  const second = before[1];
  const epSecond = second ? epForMover(second.score, true) : 0;
  const bestIsMate = before[0] && isMateForMover(before[0].score, true);
  const secondIsMate = second && isMateForMover(second.score, true);

  if (loss <= BRILLIANT_MAX_LOSS && epAfter >= BRILLIANT_MIN_AFTER &&
      (epSecond <= BRILLIANT_MAX_SECOND || (bestIsMate && !secondIsMate)) &&
      sacrificedMaterial(mv.before, mv) > 0) return "brilliant";

  if (isTop && second && !new Chess(mv.after).isCheckmate() && !isRecapture(prevMove, mv) &&
      epBest - epSecond >= GREAT_GAP && epSecond <= GREAT_MAX_SECOND) return "great";

  return base;
}

function countBy(reports, color) {
  const out = Object.fromEntries(SUMMARY_ORDER.map(k => [k, 0]));
  for (const r of reports) if (r.color === color) out[r.category]++;
  return out;
}

function pstdev(a) {
  const m = a.reduce((s, x) => s + x, 0) / a.length;
  return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / a.length);
}

export function gameAccuracy(moves, color) {
  if (!moves.length) return 100;
  const wins = [0.5, ...moves.map(m => m.whiteEp)];
  const window = Math.max(2, Math.min(8, Math.floor(moves.length / 10)));
  const weights = moves.map((_, i) => {
    const lo = Math.max(0, Math.min(i, wins.length - window));
    return Math.max(0.5, Math.min(12, pstdev(wins.slice(lo, lo + window)) * 100));
  });
  const own = moves.map((m, i) => [m, weights[i]]).filter(([m]) => m.color === color);
  if (!own.length) return 100;
  const weighted = own.reduce((s, [m, w]) => s + m.accuracy * w, 0) / own.reduce((s, [, w]) => s + w, 0);
  const harmonic = own.length / own.reduce((s, [m]) => s + 1 / Math.max(m.accuracy, 1e-3), 0);
  return (weighted + harmonic) / 2;
}
