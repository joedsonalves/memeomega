"""The dashboard: one page, one JSON endpoint, no framework and no build step.

`http.server` is enough for a local read-only view, and keeping it that way
means the dashboard cannot be the reason the hunt stops running. It renders in
light mode by default - this is read next to a terminal in daylight, not in a
dark room - with a toggle that remembers the choice.

    python -m omega.web
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer

from . import config, paper, store

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>MemeOmega</title>
<style>
  :root {
    color-scheme: light;
    --bg: #f6f7f9; --card: #ffffff; --line: #e3e6ea; --text: #1a1f28; --dim: #6b7583;
    --up: #14804a; --down: #c0392b; --warn: #b26a00; --accent: #0b6bcb;
    --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }
  html[data-theme="dark"] {
    color-scheme: dark;
    --bg: #0e1116; --card: #161b22; --line: #262c36; --text: #e6edf3; --dim: #8b949e;
    --up: #3fb950; --down: #f85149; --warn: #d29922; --accent: #58a6ff;
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--text); font: 14px/1.5 var(--mono); }
  .wrap { max-width: 1180px; margin: 0 auto; padding: 22px 16px 60px; }
  header { display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; margin-bottom: 4px; }
  h1 { font-size: 19px; margin: 0; letter-spacing: .5px; }
  h1 span { color: var(--accent); }
  .sub { color: var(--dim); font-size: 12.5px; margin: 0 0 18px; }
  button { font: inherit; cursor: pointer; background: var(--card); color: var(--text);
           border: 1px solid var(--line); border-radius: 6px; padding: 5px 11px; }
  button:hover { border-color: var(--accent); color: var(--accent); }
  .tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 10px; margin-bottom: 18px; }
  .tile { background: var(--card); border: 1px solid var(--line); border-radius: 8px; padding: 12px; }
  .tile b { display: block; font-size: 21px; margin-bottom: 2px; }
  .tile span { color: var(--dim); font-size: 10.5px; letter-spacing: .8px; text-transform: uppercase; }
  .card { background: var(--card); border: 1px solid var(--line); border-radius: 8px; padding: 14px; margin-bottom: 16px; }
  .card h2 { font-size: 11px; letter-spacing: 1.6px; text-transform: uppercase; color: var(--dim); margin: 0 0 10px; }
  .scroll { overflow-x: auto; }
  table { border-collapse: collapse; width: 100%; font-size: 12.5px; }
  th, td { text-align: right; padding: 6px 8px; border-bottom: 1px solid var(--line); white-space: nowrap; }
  th:first-child, td:first-child { text-align: left; }
  th { color: var(--dim); font-weight: 400; font-size: 10.5px; letter-spacing: .8px; text-transform: uppercase; }
  .up { color: var(--up); } .down { color: var(--down); } .dim { color: var(--dim); } .warn { color: var(--warn); }
  .pill { font-size: 10px; letter-spacing: .6px; padding: 1px 7px; border-radius: 999px; border: 1px solid var(--line); }
  .pill.CLEAN { color: var(--up); border-color: var(--up); }
  .pill.BLOCKED { color: var(--down); border-color: var(--down); }
  .pill.SUSPECT, .pill.UNKNOWN { color: var(--warn); border-color: var(--warn); }
  .empty { color: var(--dim); padding: 8px 0; }
  footer { color: var(--dim); font-size: 11.5px; margin-top: 22px; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>Meme<span>Omega</span></h1>
    <button onclick="toggleTheme()" id="theme">dark</button>
    <span class="dim" id="updated"></span>
  </header>
  <p class="sub">Hunting the launch that goes somewhere. Fictitious money, no wallet, no chain interaction.</p>

  <div class="tiles" id="tiles"></div>

  <div class="card">
    <h2>Open positions</h2>
    <div class="scroll" id="positions"><div class="empty">none</div></div>
  </div>

  <div class="card">
    <h2>Paper trades</h2>
    <div class="scroll" id="trades"><div class="empty">none yet</div></div>
  </div>

  <div class="card">
    <h2>Loudest first minutes</h2>
    <div class="scroll" id="loudest"><div class="empty">nothing measured yet</div></div>
  </div>

  <div class="card">
    <h2>Why it did not buy</h2>
    <div class="scroll" id="skips"><div class="empty">no refusals recorded</div></div>
  </div>

  <div class="card">
    <h2>API budget this month</h2>
    <div class="scroll" id="budget"></div>
  </div>

  <footer id="foot"></footer>
</div>

<script>
const $ = (id) => document.getElementById(id);
const usd = (v) => v === null || v === undefined ? '—'
  : (v >= 1000 || v <= -1000) ? '$' + Math.round(v).toLocaleString('en-US')
  : '$' + Number(v).toFixed(2);
const esc = (s) => String(s ?? '').replace(/[<>&"]/g, c => ({'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;'}[c]));
const sign = (v) => v > 0 ? 'up' : v < 0 ? 'down' : 'dim';

function toggleTheme() {
  const atual = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', atual);
  $('theme').textContent = atual === 'dark' ? 'light' : 'dark';
  try { localStorage.setItem('omega-theme', atual); } catch (e) {}
}
try {
  const salvo = localStorage.getItem('omega-theme');
  if (salvo === 'dark') { document.documentElement.setAttribute('data-theme', 'dark'); $('theme').textContent = 'light'; }
} catch (e) {}

function tabela(colunas, linhas, render) {
  if (!linhas.length) return '<div class="empty">none</div>';
  return `<table><tr>${colunas.map(c => `<th>${c}</th>`).join('')}</tr>${linhas.map(render).join('')}</table>`;
}

async function carregar() {
  const d = await (await fetch('/api/state')).json();
  const c = d.wallet;
  const equity = c.cash_usd + (d.positions_value_usd || 0);
  $('tiles').innerHTML = [
    ['equity', usd(equity), sign(equity - c.started_usd)],
    ['cash', usd(c.cash_usd), ''],
    ['open positions', c.open_positions, ''],
    ['realized pnl', usd(c.realized_pnl_usd), sign(c.realized_pnl_usd)],
    ['launches seen', d.counts.launches.toLocaleString('en-US'), ''],
    ['first minutes read', d.counts.measured.toLocaleString('en-US'), ''],
    ['outcomes known', d.counts.outcomes.toLocaleString('en-US'), ''],
  ].map(([rot, val, cls]) => `<div class="tile"><b class="${cls}">${val}</b><span>${rot}</span></div>`).join('');

  $('positions').innerHTML = tabela(
    ['token', 'chain', 'cost', 'entry', 'now', 'change', 'peak', 'opened'],
    d.positions,
    p => `<tr>
      <td>${esc(p.symbol || p.address.slice(0, 10))}</td>
      <td class="dim">${esc(p.chain)}</td>
      <td>${usd(p.cost_usd)}</td>
      <td class="dim">${p.entry_price_usd.toPrecision(4)}</td>
      <td>${p.price_usd ? p.price_usd.toPrecision(4) : '—'}</td>
      <td class="${sign(p.change_pct)}">${p.change_pct === null ? '—' : (p.change_pct * 100).toFixed(1) + '%'}</td>
      <td class="dim">${p.peak_multiple ? p.peak_multiple.toFixed(2) + '×' : '—'}</td>
      <td class="dim">${esc(p.opened_at)}</td>
    </tr>`);

  $('trades').innerHTML = tabela(
    ['token', 'side', 'usd', 'pnl', 'reason', 'when'],
    d.trades,
    t => `<tr>
      <td>${esc(t.symbol || t.address.slice(0, 10))}</td>
      <td class="${t.side === 'buy' ? 'dim' : ''}">${t.side}</td>
      <td>${usd(t.usd)}</td>
      <td class="${sign(t.pnl_usd)}">${t.pnl_usd === null ? '—' : usd(t.pnl_usd)}</td>
      <td class="dim" style="text-align:left;white-space:normal;max-width:380px">${esc(t.reason || '')}</td>
      <td class="dim">${esc(t.at)}</td>
    </tr>`);

  $('loudest').innerHTML = tabela(
    ['token', 'chain', 'vol 5m', 'traded', 'silent', 'peak 5m', 'safety', 'age at read'],
    d.loudest,
    l => `<tr>
      <td>${esc(l.symbol || l.address.slice(0, 10))}</td>
      <td class="dim">${esc(l.chain)}</td>
      <td class="${l.volume_5m >= 2000 ? 'up' : ''}">${usd(l.volume_5m)}</td>
      <td class="dim">${l.minutes_traded}/5</td>
      <td class="${l.silent_minutes >= 4 ? 'down' : 'dim'}">${l.silent_minutes}</td>
      <td>${l.peak_multiple ? l.peak_multiple.toFixed(2) + '×' : '—'}</td>
      <td><span class="pill ${esc(l.safety || 'UNKNOWN')}">${esc(l.safety || 'UNKNOWN')}</span></td>
      <td class="dim">${l.age_minutes === null ? '—' : l.age_minutes.toFixed(1) + 'm'}</td>
    </tr>`);

  $('skips').innerHTML = tabela(['reason', 'times'], d.skips,
    s => `<tr><td>${esc(s.reason)}</td><td>${s.times}</td></tr>`);

  $('budget').innerHTML = tabela(['source', 'used', 'monthly cap'], d.budget,
    b => `<tr><td>${esc(b.source)}</td><td>${b.calls}</td><td class="dim">${b.cap || 'no cap'}</td></tr>`);

  $('updated').textContent = 'updated ' + new Date().toLocaleTimeString();
  $('foot').textContent = `entry: 5-minute volume >= ${usd(d.rules.min_volume_5m)} with at most `
    + `${d.rules.max_silent} silent minutes · exit: hold to +${(d.rules.target * 100).toFixed(0)}% then give back `
    + `${(d.rules.giveback * 100).toFixed(0)}% of the excess · stake ${usd(d.rules.stake)}`;
}

carregar();
setInterval(carregar, 15000);
</script>
</body>
</html>
"""


def _state() -> dict:
    con = store.connect()
    paper.ensure_schema(con)
    carteira = paper.wallet(con)

    posicoes = []
    valor_aberto = 0.0
    for p in paper.open_positions(con):
        preco = con.execute(
            "SELECT json_extract(payload, '$.price_usd') preco FROM snapshots"
            " WHERE chain=? AND address=? ORDER BY taken_at_ms DESC LIMIT 1",
            (p["chain"], p["address"]),
        ).fetchone()
        atual = preco["preco"] if preco and preco["preco"] else None
        if atual:
            valor_aberto += p["quantity"] * atual
        posicoes.append({
            "symbol": p["symbol"], "address": p["address"], "chain": p["chain"],
            "cost_usd": p["cost_usd"], "entry_price_usd": p["entry_price_usd"],
            "price_usd": atual,
            "change_pct": ((atual - p["entry_price_usd"]) / p["entry_price_usd"]) if atual else None,
            "peak_multiple": (p["peak_price_usd"] / p["entry_price_usd"]) if p["peak_price_usd"] else None,
            "opened_at": _quando(p["opened_at_ms"]),
        })

    trades = [{
        "symbol": t["symbol"], "address": t["address"], "side": t["side"], "usd": t["usd"],
        "pnl_usd": t["pnl_usd"], "reason": t["reason"], "at": _quando(t["at_ms"]),
    } for t in con.execute("SELECT * FROM paper_trades ORDER BY at_ms DESC LIMIT 40")]

    loudest = []
    consulta = """
        SELECT l.symbol, v.chain, v.address, v.age_minutes, v.payload,
               (SELECT verdict FROM safety s WHERE s.chain=v.chain AND s.address=v.address
                ORDER BY taken_at_ms DESC LIMIT 1) verdict
        FROM vitals v LEFT JOIN launches l ON l.chain=v.chain AND l.address=v.address
        WHERE v.no_data=0 ORDER BY json_extract(v.payload, '$.windows.5.volume_usd') DESC LIMIT 15
    """
    for linha in con.execute(consulta):
        janela = (json.loads(linha["payload"]).get("windows") or {}).get("5") or {}
        loudest.append({
            "symbol": linha["symbol"], "chain": linha["chain"], "address": linha["address"],
            "volume_5m": janela.get("volume_usd"), "minutes_traded": janela.get("minutes_traded"),
            "silent_minutes": janela.get("silent_minutes"), "peak_multiple": janela.get("peak_multiple"),
            "safety": linha["verdict"], "age_minutes": linha["age_minutes"],
        })

    skips = [{"reason": r["reason"], "times": r["n"]} for r in con.execute(
        "SELECT reason, COUNT(*) n FROM paper_skips GROUP BY reason ORDER BY n DESC LIMIT 12")]

    budget = [{"source": b["source"], "calls": b["calls"],
               "cap": {"codex": config.CODEX_MONTHLY_CREDITS, "mobula": config.MOBULA_MONTHLY_CREDITS}.get(b["source"])}
              for b in con.execute("SELECT source, calls FROM api_usage ORDER BY calls DESC")]

    contagens = {
        "launches": con.execute("SELECT COUNT(*) FROM launches").fetchone()[0],
        "measured": con.execute("SELECT COUNT(DISTINCT address) FROM vitals WHERE no_data=0").fetchone()[0],
        "outcomes": con.execute("SELECT COUNT(*) FROM outcomes").fetchone()[0],
    }
    con.close()
    return {
        "wallet": carteira, "positions": posicoes, "positions_value_usd": valor_aberto,
        "trades": trades, "loudest": loudest, "skips": skips, "budget": budget, "counts": contagens,
        "rules": {
            "min_volume_5m": config.PAPER_MIN_VOLUME_5M, "max_silent": config.PAPER_MAX_SILENT_MINUTES,
            "target": config.PAPER_TARGET_PCT, "giveback": config.PAPER_GIVEBACK_PCT,
            "stake": config.PAPER_STAKE_USD,
        },
    }


def _quando(ms: int | None) -> str:
    if not ms:
        return ""
    from datetime import datetime, timezone

    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%d/%m %H:%M")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path.startswith("/api/state"):
            corpo = json.dumps(_state()).encode("utf-8")
            self.send_response(200)
            self.send_header("content-type", "application/json; charset=utf-8")
        else:
            corpo = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("content-type", "text/html; charset=utf-8")
        self.send_header("content-length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *args):  # keep the console for the hunt
        pass


def main() -> None:
    servidor = HTTPServer(("127.0.0.1", config.WEB_PORT), Handler)
    print(f"dashboard on http://localhost:{config.WEB_PORT}  (Ctrl+C to stop)", flush=True)
    servidor.serve_forever()


if __name__ == "__main__":
    main()
