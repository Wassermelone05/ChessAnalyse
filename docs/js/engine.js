// Dünne UCI-Hülle um Stockfish.js (WebAssembly, läuft im Browser in einem Web Worker).

export class Engine {
  constructor(url = "vendor/stockfish-19-lite-single.js") {
    this.worker = new Worker(url);
    this.listeners = new Set();
    this.worker.onmessage = e => {
      const line = typeof e.data === "string" ? e.data : String(e.data ?? "");
      for (const f of [...this.listeners]) f(line);
    };
  }

  send(cmd) { this.worker.postMessage(cmd); }

  waitFor(pred) {
    return new Promise(resolve => {
      const f = line => { if (pred(line)) { this.listeners.delete(f); resolve(line); } };
      this.listeners.add(f);
    });
  }

  async init() {
    const ok = this.waitFor(l => l.startsWith("uciok"));
    this.send("uci");
    await ok;
    this.send("setoption name Hash value 32");
    await this.isReady();
    return this;
  }

  async isReady() {
    const ok = this.waitFor(l => l.startsWith("readyok"));
    this.send("isready");
    await ok;
  }

  /** @returns {Promise<{score:{cp?:number,mate?:number}, pv:string[], depth:number}[]>} Score aus Sicht der Seite am Zug */
  async analyse(fen, { depth = 14, multipv = 2 } = {}) {
    this.send(`setoption name MultiPV value ${multipv}`);
    this.send(`position fen ${fen}`);
    const lines = [];
    const collect = line => {
      if (!line.startsWith("info ") || !line.includes(" pv ") || !line.includes(" score ")) return;
      if (line.includes("lowerbound") || line.includes("upperbound")) return;
      const tok = line.split(" ");
      const get = k => tok[tok.indexOf(k) + 1];
      const idx = (tok.includes("multipv") ? parseInt(get("multipv"), 10) : 1) - 1;
      const si = tok.indexOf("score");
      const score = tok[si + 1] === "mate" ? { mate: parseInt(tok[si + 2], 10) } : { cp: parseInt(tok[si + 2], 10) };
      lines[idx] = { score, pv: tok.slice(tok.indexOf("pv") + 1), depth: parseInt(get("depth"), 10) };
    };
    this.listeners.add(collect);
    const done = this.waitFor(l => l.startsWith("bestmove"));
    this.send(`go depth ${depth}`);
    await done;
    this.listeners.delete(collect);
    return lines.filter(Boolean);
  }

  stop() { this.send("stop"); }
  terminate() { this.worker.terminate(); }
}
