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

from . import config, paper, review, settings, store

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
  .achado { border-left: 3px solid var(--line); background: var(--card); border-radius: 6px;
            padding: 9px 12px; margin-bottom: 8px; font-size: 12.5px; }
  .achado b { display: block; margin-bottom: 2px; }
  .achado.critical { border-left-color: var(--down); } .achado.critical b { color: var(--down); }
  .achado.warning { border-left-color: var(--warn); } .achado.warning b { color: var(--warn); }
  .achado.note { border-left-color: var(--dim); } .achado.note b { color: var(--dim); }
  .achado span { color: var(--dim); }
  .cfg-group { margin-bottom: 16px; }
  .cfg-group h3 { font-size: 10.5px; letter-spacing: 1.4px; text-transform: uppercase;
                  color: var(--accent); margin: 0 0 8px; }
  .cfg-row { display: grid; grid-template-columns: 1fr 130px; gap: 10px; align-items: center;
             padding: 6px 0; border-bottom: 1px solid var(--line); }
  .cfg-row label { font-size: 12.5px; }
  .cfg-row .help { display: block; color: var(--dim); font-size: 10.5px; margin-top: 2px; }
  .cfg-row input[type=text] { font: inherit; text-align: right; padding: 5px 8px; border-radius: 5px;
                              border: 1px solid var(--line); background: var(--bg); color: var(--text); width: 100%; }
  .cfg-row input.dirty { border-color: var(--warn); }
  .tok { margin-left: 6px; white-space: nowrap; }
  .tok-btn { font: inherit; font-size: 10px; letter-spacing: .3px; cursor: pointer; text-decoration: none;
             background: var(--bg); color: var(--dim); border: 1px solid var(--line);
             border-radius: 4px; padding: 1px 6px; margin-left: 3px; display: inline-block; }
  .tok-btn:hover { color: var(--accent); border-color: var(--accent); }
  .tok-btn.copied { color: var(--up); border-color: var(--up); }
  .cfg-row input[type=checkbox] { width: 17px; height: 17px; justify-self: end; accent-color: var(--accent); }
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

  <div id="review"></div>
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
    <h2>Settings <span class="dim" id="cfg-status"></span></h2>
    <p class="dim" style="margin:0 0 10px;font-size:11.5px">
      Saved here and read at the moment of use - a change takes effect on the next cycle, with no
      restart. The .env holds only what cannot change while it runs: API keys and the database path.
    </p>
    <div id="settings"></div>
    <button onclick="salvar()" id="cfg-save" style="margin-top:10px">Save settings</button>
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
// Prices are read by a person, not parsed by a machine: plain decimals, never
// scientific notation. A memecoin at 0.0000000047 is long and it is also what
// the price IS - writing it as 4.7e-9 makes the reader do the conversion, and
// puts two numbers of the same kind in two different alphabets.
const preco = (v) => {
  if (v === null || v === undefined) return '—';
  const n = Number(v);
  if (n === 0) return '0';
  const casas = Math.min(18, Math.max(2, 4 - Math.floor(Math.log10(Math.abs(n)))));
  return n.toFixed(casas).replace(/(\.\d*?[1-9])0+$/, '$1').replace(/\.0+$/, '');
};
const esc = (s) => String(s ?? '').replace(/[<>&"]/g, c => ({'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;'}[c]));
const sign = (v) => v > 0 ? 'up' : v < 0 ? 'down' : 'dim';
// Notes explaining a missing price belong in the row, but a refusal reason is
// a sentence long - the whole of it stays in the tooltip.
const corte = (s, n = 42) => String(s).length > n ? String(s).slice(0, n - 1) + '…' : String(s);

// Where to look at the token outside this dashboard. DexScreener carries the
// chart AND the market cap on every chain hunted here, Robinhood included -
// which is why it is the chart button rather than a per-chain patchwork.
const DEXSCREENER = {robinhood: 'robinhood', solana: 'solana', bnb: 'bsc', base: 'base', ethereum: 'ethereum'};
const EXPLORER = {
  robinhood: a => `https://robinhoodchain.blockscout.com/token/${a}`,
  solana: a => `https://solscan.io/token/${a}`,
  bnb: a => `https://bscscan.com/token/${a}`,
  base: a => `https://basescan.org/token/${a}`,
  ethereum: a => `https://etherscan.io/token/${a}`,
};

function botoes(chain, address) {
  const dex = DEXSCREENER[chain];
  const explorer = EXPLORER[chain] ? EXPLORER[chain](address) : null;
  return `<span class="tok">
    <button class="tok-btn" title="copy contract address" onclick="copiar(this,'${esc(address)}')">⧉</button>
    ${dex ? `<a class="tok-btn" target="_blank" rel="noopener" title="chart and market cap on DexScreener"
             href="https://dexscreener.com/${dex}/${esc(address)}">chart</a>` : ''}
    ${explorer ? `<a class="tok-btn" target="_blank" rel="noopener" title="contract on the explorer"
             href="${explorer}">explorer</a>` : ''}
  </span>`;
}

async function copiar(botao, texto) {
  try { await navigator.clipboard.writeText(texto); } catch (e) {
    const t = document.createElement('textarea');
    t.value = texto; document.body.appendChild(t); t.select();
    try { document.execCommand('copy'); } catch (e2) {}
    t.remove();
  }
  const antes = botao.textContent;
  botao.textContent = 'copied'; botao.classList.add('copied');
  setTimeout(() => { botao.textContent = antes; botao.classList.remove('copied'); }, 1200);
}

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
  $('review').innerHTML = (d.review || []).map(a =>
    `<div class="achado ${esc(a.level)}"><b>${esc(a.title)}</b><span>${esc(a.detail)}</span></div>`).join('');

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
      <td>${esc(p.symbol || p.address.slice(0, 10))}${botoes(p.chain, p.address)}</td>
      <td class="dim">${esc(p.chain)}</td>
      <td>${usd(p.cost_usd)}</td>
      <td class="dim">${preco(p.entry_price_usd)}</td>
      <td>${preco(p.price_usd)}<br><span class="${p.stale ? 'warn' : 'dim'}" style="font-size:10px"
          title="${esc(p.price_note)}">${esc(p.price_age)}${p.price_note ? ' · ' + esc(corte(p.price_note)) : ''}</span></td>
      <td class="${p.stale ? 'warn' : sign(p.change_pct)}" title="${p.stale ? 'the price behind this change is not current' : ''}"
          >${p.change_pct === null ? '—' : (p.change_pct * 100).toFixed(1) + '%'}${p.stale ? ' ⚠' : ''}</td>
      <td class="dim">${p.peak_multiple ? p.peak_multiple.toFixed(2) + '×' : '—'}</td>
      <td class="dim">${esc(p.opened_at)}</td>
    </tr>`);

  $('trades').innerHTML = tabela(
    ['token', 'side', 'usd', 'pnl', 'reason', 'when'],
    d.trades,
    t => `<tr>
      <td>${esc(t.symbol || t.address.slice(0, 10))}${botoes(t.chain, t.address)}</td>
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
      <td>${esc(l.symbol || l.address.slice(0, 10))}${botoes(l.chain, l.address)}</td>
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
  const saida = d.rules.stop_win > 0
    ? `stop-win at +${(d.rules.stop_win * 100).toFixed(0)}% (hold-until and give-back ignored)`
    : `hold to +${(d.rules.target * 100).toFixed(0)}% then give back `
      + `${(d.rules.giveback * 100).toFixed(0)}% of the excess`;
  // How often it LOOKS belongs next to what it looks for: an exit rule is only
  // as sharp as the interval it is checked on.
  const olhada = d.rules.watch_seconds > 0
    ? `checked every ${d.rules.watch_seconds}s`
    : 'checked once per cycle';
  $('foot').textContent = `entry: 5-minute volume >= ${usd(d.rules.min_volume_5m)} with at most `
    + `${d.rules.max_silent} silent minutes · exit: ${saida}, ${olhada} · stake ${usd(d.rules.stake)}`;
}

let cfgDefs = [], cfgDirty = false;

async function carregarConfig(forcar) {
  if (cfgDirty && !forcar) return;
  cfgDefs = await (await fetch('/api/settings')).json();
  cfgDirty = false;
  $('cfg-status').textContent = '';
  const grupos = [];
  for (const d of cfgDefs) {
    let g = grupos.find(x => x.nome === d.group);
    if (!g) { g = {nome: d.group, campos: []}; grupos.push(g); }
    g.campos.push(d);
  }
  $('settings').innerHTML = grupos.map(g => `
    <div class="cfg-group">
      <h3>${esc(g.nome)}</h3>
      ${g.campos.map(c => `
        <div class="cfg-row">
          <label for="cfg-${c.key}">${esc(c.label)}<span class="help">${esc(c.help)}</span></label>
          ${c.kind === 'bool'
            ? `<input type="checkbox" id="cfg-${c.key}" ${c.value ? 'checked' : ''} onchange="sujar(this)">`
            : `<input type="text" id="cfg-${c.key}" value="${esc(c.value)}" oninput="sujar(this)">`}
        </div>`).join('')}
    </div>`).join('');
}

function sujar(el) {
  cfgDirty = true;
  el.classList.add('dirty');
  $('cfg-status').textContent = 'unsaved';
}

async function salvar() {
  const corpo = {};
  for (const d of cfgDefs) {
    const el = $('cfg-' + d.key);
    if (!el) continue;
    corpo[d.key] = d.kind === 'bool' ? (el.checked ? 'true' : 'false') : el.value;
  }
  $('cfg-save').disabled = true;
  const r = await fetch('/api/settings', {method: 'POST', headers: {'content-type': 'application/json'},
                                          body: JSON.stringify(corpo)});
  const d = await r.json();
  $('cfg-save').disabled = false;
  $('cfg-status').textContent = d.error ? ('not saved - ' + d.error) : ('saved ' + new Date().toLocaleTimeString());
  // On a failure NOTHING was written, so the edits stay marked as unsaved. It
  // used to clear them either way, which made a refused save look like a
  // successful one until the next reload put the old numbers back.
  if (!d.error) {
    cfgDirty = false;
    document.querySelectorAll('.cfg-row input').forEach(e => e.classList.remove('dirty'));
    carregar();
  }
}

carregar();
carregarConfig();
setInterval(carregar, 15000);
setInterval(() => carregarConfig(false), 60000);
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
    # The price is read from the position itself, where only a reading that was
    # BELIEVED is ever written. It used to come from the newest snapshot, and a
    # refused reading was being stored back as a fresh one - so a change frozen
    # for hours carried a timestamp saying "just now".
    # Stale has to mean "older than this thing normally is", and that changed
    # when the watch pass started re-pricing every ten seconds. Ten minutes was
    # a sane floor when a price arrived once a cycle; now a price two minutes
    # old is already a price nobody could refresh, and a threshold that never
    # trips is a threshold that never warns.
    ciclo = settings.get(con, "cycle_seconds")
    olhada = settings.get(con, "watch_seconds")
    esperado = (olhada + ciclo) if olhada > 0 else ciclo * 3
    parado_apos = max(2.0, esperado * 2 / 60.0)
    for p in paper.open_positions(con):
        atual = p["last_price_usd"]
        idade = _minutos(p["last_price_at_ms"])
        parado = atual is None or idade is None or idade > parado_apos
        if atual:
            valor_aberto += p["quantity"] * atual
        posicoes.append({
            "symbol": p["symbol"], "address": p["address"], "chain": p["chain"],
            "cost_usd": p["cost_usd"], "entry_price_usd": p["entry_price_usd"],
            "price_usd": atual,
            "price_age": _idade(p["last_price_at_ms"]),
            "stale": parado,
            "price_note": p["price_note"] or "",
            "change_pct": ((atual - p["entry_price_usd"]) / p["entry_price_usd"]) if atual else None,
            "peak_multiple": (p["peak_price_usd"] / p["entry_price_usd"]) if p["peak_price_usd"] else None,
            "opened_at": _quando(p["opened_at_ms"]),
        })

    trades = [{
        "symbol": t["symbol"], "address": t["address"], "chain": t["chain"], "side": t["side"], "usd": t["usd"],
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
    con2 = con
    resultado = {
        "review": review.as_dicts(con),
        "wallet": carteira, "positions": posicoes, "positions_value_usd": valor_aberto,
        "trades": trades, "loudest": loudest, "skips": skips, "budget": budget, "counts": contagens,
        "rules": {
            "min_volume_5m": settings.get(con2, "paper_min_volume_5m"),
            "max_silent": settings.get(con2, "paper_max_silent_minutes"),
            "watch_seconds": settings.get(con2, "watch_seconds"),
            "stop_win": settings.get(con2, "paper_stop_win_pct"),
            "target": settings.get(con2, "paper_target_pct"),
            "giveback": settings.get(con2, "paper_giveback_pct"),
            "stake": settings.get(con2, "paper_stake_usd"),
        },
    }
    con.close()
    return resultado


def _minutos(ms: int | None) -> float | None:
    return None if not ms else (store.now_ms() - ms) / 60_000


def _idade(ms: int | None) -> str:
    """How old the price is. A stale number that looks live is worse than none."""
    if not ms:
        return "no price"
    minutos = (store.now_ms() - ms) / 60_000
    if minutos < 1:
        return "just now"
    if minutos < 90:
        return f"{minutos:.0f} min ago"
    return f"{minutos / 60:.1f} h ago"


def _quando(ms: int | None) -> str:
    if not ms:
        return ""
    from datetime import datetime, timezone

    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%d/%m %H:%M")


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        if not self.path.startswith("/api/settings"):
            self.send_error(404)
            return
        tamanho = int(self.headers.get("content-length") or 0)
        try:
            valores = json.loads(self.rfile.read(tamanho).decode("utf-8"))
            con = store.connect()
            try:
                gravados = settings.set_many(
                    con, {k: v for k, v in valores.items() if k in settings.BY_KEY})
            finally:
                con.close()
            corpo = json.dumps({"saved": len(gravados)}).encode("utf-8")
            self.send_response(200)
        except Exception as erro:
            corpo = json.dumps({"error": str(erro)}).encode("utf-8")
            self.send_response(400)
        self.send_header("content-type", "application/json; charset=utf-8")
        self.send_header("content-length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):  # noqa: N802
        if self.path.startswith("/api/settings"):
            con = store.connect()
            corpo = json.dumps(settings.for_form(con)).encode("utf-8")
            con.close()
            self.send_response(200)
            self.send_header("content-type", "application/json; charset=utf-8")
        elif self.path.startswith("/api/state"):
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
