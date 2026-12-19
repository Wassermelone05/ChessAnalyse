import { Chess } from "../vendor/chess.js";
import { analyseGame, CATEGORIES, SUMMARY_ORDER, loadBook } from "./analysis.js";
import { Engine } from "./engine.js";
import { recentGames, resultFor } from "./chesscom.js";

const $ = id => document.getElementById(id);
const store = {
  get: (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* voll – egal */ } },
};

// ------------------------------------------------------------------ Startseite

const username = $("username"), depthSel = $("depth"), statusEl = $("status"), gamesEl = $("games");
username.value = store.get("username", "");
depthSel.value = String(store.get("depth", 13));
depthSel.onchange = () => store.set("depth", +depthSel.value);

$("userForm").onsubmit = e => { e.preventDefault(); loadGames(); };
$("pgnBtn").onclick = () => {
  const pgn = $("pgnInput").value.trim();
  if (pgn) openAnalysis({ pgn, key: null, me: username.value });
};

const TIME_ICON = { bullet: "⚡", blitz: "🔥", rapid: "⏱", daily: "☀️", classical: "🐢" };
const RES_TEXT = { win: "Sieg", loss: "Niederlage", draw: "Remis" };

async function loadGames() {
  const name = username.value.trim();
  if (!name) return;
  store.set("username", name);
  statusEl.textContent = "Lade Partien …";
  gamesEl.innerHTML = "";
  try {
    const games = await recentGames(name, 30);
    statusEl.textContent = games.length ? "Partie antippen zum Analysieren:" : "Keine Partien gefunden.";
    const cache = store.get("analyses", {});
    for (const g of games) {
      const iAmWhite = g.white.username.toLowerCase() === name.toLowerCase();
      const opp = iAmWhite ? g.black : g.white;
      const res = resultFor(g, name);
      const date = new Date(g.end_time * 1000).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "2-digit" });
      const done = Object.keys(cache).some(k => k.startsWith(g.url + "|"));
      const li = document.createElement("li");
      li.innerHTML = `
        <span class="tc">${TIME_ICON[g.time_class] ?? "♟"}</span>
        <span class="who"><b>${esc(opp.username)}</b> <small>(${opp.rating ?? "?"})</small><br>
          <small>${iAmWhite ? "⚪ Weiß" : "⚫ Schwarz"} · ${date}${done ? " · ✅ analysiert" : ""}</small></span>
        <span class="res ${res}">${RES_TEXT[res]}</span>`;
      li.onclick = () => openAnalysis({ pgn: g.pgn, key: g.url, me: name });
      gamesEl.appendChild(li);
    }
  } catch (err) {
    statusEl.textContent = "Fehler: " + err.message;
  }
}

function esc(s) { return String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }

// ------------------------------------------------------------------ Analyse

let engine = null, job = null, report = null, idx = 0, flipped = false, headers = {}, startFen = new Chess().fen();

$("backBtn").onclick = () => {
  if (job) { job.aborted = true; engine?.terminate(); engine = null; job = null; }
  show("home");
};

function show(id) {
  for (const v of document.querySelectorAll(".view")) v.classList.toggle("hidden", v.id !== id);
  window.scrollTo(0, 0);
}

async function openAnalysis({ pgn, key, me }) {
  try {
    const c = new Chess();
    c.loadPgn(pgn);
    headers = c.getHeaders ? c.getHeaders() : c.header();
    startFen = c.history({ verbose: true })[0]?.before ?? c.fen();
  } catch (err) {
    alert("PGN konnte nicht gelesen werden: " + err.message);
    return;
  }
  flipped = !!me && (headers.Black ?? "").toLowerCase() === me.toLowerCase();
  report = null; idx = 0;
  show("analysis");
  $("opening").textContent = "";
  $("summary").innerHTML = ""; $("moves").innerHTML = ""; $("moveInfo").innerHTML = "";
  render();

  const depth = +depthSel.value;
  const cacheKey = key ? `${key}|${depth}` : null;
  const cache = store.get("analyses", {});
  if (cacheKey && cache[cacheKey]) {
    report = cache[cacheKey];
    $("progress").classList.add("hidden");
    render();
    return;
  }

  $("progress").classList.remove("hidden");
  setProgress(0, 1, "Starte Stockfish …");
  const myJob = job = { aborted: false };
  try {
    if (!engine) engine = await new Engine().init();
    await loadBook();
    const r = await analyseGame(pgn, engine, {
      depth, signal: myJob,
      onProgress: (i, n) => setProgress(i, n, `Analysiere Stellung ${i} / ${n}`),
    });
    if (myJob.aborted) return;
    report = r;
    if (cacheKey) {
      const entries = Object.entries(store.get("analyses", {})).slice(-14);
      store.set("analyses", Object.fromEntries([...entries, [cacheKey, r]]));
    }
    $("progress").classList.add("hidden");
    render();
  } catch (err) {
    if (!myJob.aborted) setProgress(0, 1, "Fehler: " + err.message);
  } finally {
    if (job === myJob) job = null;
  }
}

function setProgress(i, n, text) {
  $("progressFill").style.width = `${(100 * i) / n}%`;
  $("progressText").textContent = text;
}

// ------------------------------------------------------------------ Darstellung

function currentFen() {
  if (report && idx > 0) return report.moves[idx - 1].fenAfter;
  return startFen;
}

function render() {
  renderPlayers();
  renderBoard();
  renderEval();
  renderMoveInfo();
  renderSummary();
  renderMoveList();
}

function renderPlayers() {
  const acc = report?.accuracy;
  const fmt = (c, name, elo) => `<span class="dot ${c}"></span><b>${esc(name ?? (c === "w" ? "Weiß" : "Schwarz"))}</b>
    <small>${elo ? `(${esc(elo)})` : ""}</small>${acc ? `<span class="acc">${acc[c].toFixed(1)} %</span>` : ""}`;
  const w = fmt("w", headers.White, headers.WhiteElo), b = fmt("b", headers.Black, headers.BlackElo);
  $("playerTop").innerHTML = flipped ? w : b;
  $("playerBottom").innerHTML = flipped ? b : w;
  if (report?.opening) $("opening").textContent = report.opening;
}

const FILES = "abcdefgh";
function sqXY(sq) {
  let x = FILES.indexOf(sq[0]), y = 8 - +sq[1];
  if (flipped) { x = 7 - x; y = 7 - y; }
  return [x, y];
}

function renderBoard() {
  const board = new Chess(currentFen()).board();
  const mv = report && idx > 0 ? report.moves[idx - 1] : null;
  let html = "";
  for (let r = 0; r < 8; r++) {
    for (let f = 0; f < 8; f++) {
      const rr = flipped ? 7 - r : r, ff = flipped ? 7 - f : f;
      const sq = FILES[ff] + (8 - rr);
      const p = board[rr][ff];
      const light = (rr + ff) % 2 === 0;
      const hl = mv && (sq === mv.from || sq === mv.to) ? " hl" : "";
      const coordR = f === 0 ? `<i class="cr">${8 - rr}</i>` : "";
      const coordF = r === 7 ? `<i class="cf">${FILES[ff]}</i>` : "";
      html += `<div class="sq ${light ? "l" : "d"}${hl}">${coordR}${coordF}${p ? `<img src="pieces/${p.color}${p.type.toUpperCase()}.svg" alt="">` : ""}</div>`;
    }
  }
  // Kategorie-Abzeichen + Pfeil für den besseren Zug
  if (mv) {
    const cat = CATEGORIES[mv.category];
    const [x, y] = sqXY(mv.to);
    html += `<span class="badge" style="left:calc(${x + 1} * 12.5% - 5.5%);top:calc(${y} * 12.5% - 2.5%);background:${cat.color}">${cat.sym}</span>`;
    if (mv.best && !["best", "book", "forced", "brilliant", "great"].includes(mv.category)) {
      const [x1, y1] = sqXY(mv.best.from), [x2, y2] = sqXY(mv.best.to);
      html += `<svg class="arrows" viewBox="0 0 8 8"><defs><marker id="ah" markerWidth="3" markerHeight="3" refX="1.5" refY="1.5" orient="auto"><path d="M0,0 L3,1.5 L0,3 z" fill="#81b64c"/></marker></defs>
        <line x1="${x1 + .5}" y1="${y1 + .5}" x2="${x2 + .5 - (x2 - x1) * .12}" y2="${y2 + .5 - (y2 - y1) * .12}" stroke="#81b64c" stroke-width=".17" stroke-linecap="round" marker-end="url(#ah)" opacity=".85"/></svg>`;
    }
  }
  $("board").innerHTML = html;
}

function renderEval() {
  const mv = report && idx > 0 ? report.moves[idx - 1] : null;
  const white = mv ? mv.whiteEp : 0.5;
  $("evalfill").style.height = `${white * 100}%`;
  $("evalbar").classList.toggle("flipped", flipped);
  $("evaltext").textContent = mv ? mv.evalAfter : "";
}

function moveLabel(m) { return `${Math.ceil(m.ply / 2)}${m.color === "w" ? "." : "…"} ${m.san}`; }

function renderMoveInfo() {
  const el = $("moveInfo");
  if (!report) { el.innerHTML = ""; return; }
  if (idx === 0) {
    el.innerHTML = `<div class="mi-title">Startstellung</div><small>Mit ▶ oder Wischen durch die Partie gehen, oder unten einen Zug antippen.</small>`;
    return;
  }
  const m = report.moves[idx - 1], cat = CATEGORIES[m.category];
  let html = `<div class="mi-title"><span class="pill" style="background:${cat.color}">${cat.sym}</span>
    <b>${moveLabel(m)}</b> ist <b style="color:${cat.color}">${cat.de}</b><span class="mi-eval">${m.evalAfter}</span></div>`;
  if (m.best && !["best", "book", "forced", "brilliant", "great"].includes(m.category)) {
    html += `<div>Besser war <b>${esc(m.best.san)}</b> <small class="line">${esc(m.best.line.join(" "))}</small></div>`;
  }
  if (m.category !== "book") html += `<small>Verlust: ${(m.loss * 100).toFixed(1)} % · Zug-Genauigkeit ${m.accuracy.toFixed(0)} %</small>`;
  el.innerHTML = html;
}

function renderSummary() {
  const el = $("summary");
  if (!report) { el.innerHTML = ""; return; }
  let rows = "";
  for (const k of SUMMARY_ORDER) {
    const w = report.counts.w[k], b = report.counts.b[k];
    if (!w && !b) continue;
    const c = CATEGORIES[k];
    rows += `<tr><td><span class="pill" style="background:${c.color}">${c.sym}</span> ${c.de}</td><td>${w}</td><td>${b}</td></tr>`;
  }
  el.innerHTML = `<table><thead><tr><th></th><th>${esc(headers.White ?? "Weiß")}</th><th>${esc(headers.Black ?? "Schwarz")}</th></tr></thead>
    <tbody><tr class="accrow"><td>Genauigkeit</td><td>${report.accuracy.w.toFixed(1)}</td><td>${report.accuracy.b.toFixed(1)}</td></tr>${rows}</tbody></table>`;
}

function renderMoveList() {
  const el = $("moves");
  if (!report) { el.innerHTML = ""; return; }
  let html = "";
  report.moves.forEach((m, i) => {
    const c = CATEGORIES[m.category];
    if (m.color === "w" || i === 0) html += `<span class="num">${Math.ceil(m.ply / 2)}.${m.color === "b" ? "…" : ""}</span>`;
    html += `<button class="mv${i + 1 === idx ? " active" : ""}" data-i="${i + 1}"><span class="pill sm" style="background:${c.color}">${c.sym}</span>${esc(m.san)}</button>`;
  });
  el.innerHTML = html;
  el.querySelector(".active")?.scrollIntoView({ block: "nearest" });
}

$("moves").onclick = e => {
  const b = e.target.closest("button[data-i]");
  if (b) go(+b.dataset.i);
};

function go(i) {
  if (!report) return;
  idx = Math.max(0, Math.min(report.moves.length, i));
  renderBoard(); renderEval(); renderMoveInfo();
  for (const b of $("moves").querySelectorAll("button.mv")) b.classList.toggle("active", +b.dataset.i === idx);
  $("moves").querySelector(".active")?.scrollIntoView({ block: "nearest" });
}

document.querySelector(".navbtns").onclick = e => {
  const n = e.target.closest("button")?.dataset.nav;
  if (!n) return;
  if (n === "flip") { flipped = !flipped; render(); return; }
  go({ first: 0, prev: idx - 1, next: idx + 1, last: Infinity }[n]);
};

document.addEventListener("keydown", e => {
  if ($("analysis").classList.contains("hidden")) return;
  if (e.key === "ArrowLeft") go(idx - 1);
  if (e.key === "ArrowRight") go(idx + 1);
});

// Wischen auf dem Brett
let touchX = null;
$("board").addEventListener("touchstart", e => { touchX = e.touches[0].clientX; }, { passive: true });
$("board").addEventListener("touchend", e => {
  if (touchX === null) return;
  const dx = e.changedTouches[0].clientX - touchX;
  if (Math.abs(dx) > 40) go(idx + (dx < 0 ? 1 : -1));
  touchX = null;
});

// ------------------------------------------------------------------ Start

if (username.value) loadGames();
