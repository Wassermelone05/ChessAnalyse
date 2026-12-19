// Partien über die öffentliche chess.com Published-Data-API laden (kein Login nötig).

const API = "https://api.chess.com/pub";

async function getJson(url) {
  const r = await fetch(url, { headers: { Accept: "application/json" } });
  if (r.status === 404) throw new Error("Spieler nicht gefunden");
  if (r.status === 429) throw new Error("chess.com bremst gerade (zu viele Anfragen) – kurz warten");
  if (!r.ok) throw new Error(`chess.com antwortet mit Fehler ${r.status}`);
  return r.json();
}

/** Letzte `count` Standard-Schach-Partien eines Spielers, neueste zuerst. */
export async function recentGames(username, count = 30) {
  const { archives } = await getJson(`${API}/player/${encodeURIComponent(username.trim().toLowerCase())}/games/archives`);
  const games = [];
  for (const url of [...archives].reverse()) {
    const { games: g } = await getJson(url);
    games.push(...g.filter(x => (x.rules ?? "chess") === "chess" && x.pgn).sort((a, b) => b.end_time - a.end_time));
    if (games.length >= count) break;
  }
  return games.slice(0, count);
}

const RESULT = {
  win: "win", checkmated: "loss", resigned: "loss", timeout: "loss", abandoned: "loss", lose: "loss",
  bughousepartnerlose: "loss", agreed: "draw", repetition: "draw", stalemate: "draw", insufficient: "draw",
  "50move": "draw", timevsinsufficient: "draw",
};

/** Ergebnis aus Sicht von `username`: "win" | "loss" | "draw" */
export function resultFor(game, username) {
  const me = game.white.username.toLowerCase() === username.toLowerCase() ? game.white : game.black;
  return RESULT[me.result] ?? "draw";
}
