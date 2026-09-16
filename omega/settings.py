"""Settings that can be changed while it runs, instead of by editing files.

The `.env` holds what cannot change at runtime - API keys, the database path.
Everything that governs the hunt lives here: one definition per setting, and
from that single definition comes the typed read, the dashboard form and the
help text. Adding a knob is adding a line.

Two rules that matter more than they look:

* **Read at the moment of use**, never cached in a module variable. The value
  is expected to change mid-cycle, from the dashboard, and take effect on the
  next one.
* **The `.env` is the default, not the authority.** A setting saved here wins;
  a setting never touched falls back to the environment, which falls back to
  the value written in the definition below.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from . import config


@dataclass(frozen=True)
class Setting:
    key: str
    kind: str  # "bool" | "int" | "float" | "usd" | "pct" | "text"
    default: Any
    label: str
    help: str
    group: str


# pct is stored as a fraction: the form shows 50, the code receives 0.5.
DEFINITIONS: list[Setting] = [
    # --- what gets hunted ---
    Setting("chains", "text", ",".join(config.CHAINS), "Chains to hunt",
            "Comma-separated. Only Codex, Mobula, Birdeye and DexScreener reach Robinhood Chain; "
            "GeckoTerminal does not. Removing a chain stops discovery there immediately.", "Hunt"),
    Setting("cycle_seconds", "int", config.CYCLE_SECONDS, "Seconds between cycles",
            "How often the loop runs. It does not control API spending on its own - a metered "
            "source refuses early when a call would run ahead of its monthly pace.", "Hunt"),
    Setting("discovery_min_volume_5m", "usd", 50.0, "Discovery floor (5-min volume)",
            "Codex filters by this SERVER-SIDE, which is what makes one request replace dozens. "
            "Zero would return every launch and spend the quota describing the graveyard.", "Hunt"),
    Setting("portrait_min_age_minutes", "float", 6.0, "Measure from this age (min)",
            "The five-minute window has to have elapsed before it can be judged. Measuring at "
            "thirty seconds old reported four silent minutes out of five for every launch, because "
            "four of them had not happened yet.", "Hunt"),
    Setting("portrait_max_age_minutes", "float", 20.0, "Stop measuring after (min)",
            "Past this the window this project cares about has closed. Of the launches that "
            "eventually gained 50% or more, the median peak was at minute 20.", "Hunt"),
    Setting("watch_seconds", "int", 10, "Watch open positions every (s)",
            "Between cycles the open positions are re-priced this often, on the keyless batch "
            "alone - one request per chain, about 12% of DexScreener's limit at five seconds. It "
            "does not make entries faster: the entry rule needs five minutes of the launch to have "
            "HAPPENED, and no amount of polling creates minutes. What it changes is the exit - a "
            "stop-win checked once every two minutes is a stop-win measured in luck. 0 turns it "
            "off. It pauses while a cycle is running, so the real gap is this plus the cycle.", "Hunt"),
    Setting("measure_per_cycle", "int", 12, "Launches measured per cycle",
            "Upper bound per cycle, shared fairly between chains so the busiest one does not take "
            "every slot.", "Hunt"),

    # --- paper trading ---
    Setting("paper_trading", "bool", config.PAPER_TRADING, "Paper trading",
            "Fictitious money. No wallet is touched, no key is used, nothing is signed.", "Paper trading"),
    Setting("paper_stake_usd", "usd", config.PAPER_STAKE_USD, "Stake per launch (US$)",
            "Fixed dollars, not a percentage: this is a lottery ticket, many small equal bets. "
            "Watch the friction - at $1, gas both legs plus DEX fee is about 11% to win back.", "Paper trading"),
    Setting("paper_max_positions", "int", config.PAPER_MAX_POSITIONS, "Maximum open positions",
            "Risk stop. 0 removes the limit.", "Paper trading"),
    Setting("paper_max_per_symbol", "int", 1, "Maximum positions per symbol",
            "A token is identified by its contract, never by its name - but four contracts sharing "
            "one name are four tickets on the same hype, usually from the same deployer. It "
            "happened: the same meme was bought four times across two chains, the addresses ending "
            "in matching vanity suffixes. 0 removes the limit.", "Paper trading"),
    Setting("paper_min_volume_5m", "usd", config.PAPER_MIN_VOLUME_5M, "Entry: 5-minute volume floor",
            "The number this whole project exists to find. FLYBRAIN traded $36,796 in its first "
            "five minutes; a dead launch traded $3. Anything between separates that sample, which "
            "is another way of saying the sample does not choose one yet.", "Paper trading"),
    Setting("paper_max_silent_minutes", "int", config.PAPER_MAX_SILENT_MINUTES, "Entry: silent minutes allowed",
            "Of the first five minutes, how many may have no trade at all. FLYBRAIN had none.", "Paper trading"),
    Setting("paper_min_peak_multiple", "float", 1.2, "Entry: minimum peak in the window",
            "The price must actually have GONE UP. Volume alone bought a token that traded $24,449 "
            "in five minutes while falling 47% from its first bar - noise is not direction. "
            "FLYBRAIN reached 3.82x by minute five; the launch that was dumping reached 1.00x.", "Paper trading"),
    Setting("paper_max_drawdown", "pct", 0.35, "Entry: maximum fall from the first bar",
            "Refuse a launch already this far below the price of its own first candle. It is the "
            "same lesson from the other side: a token being sold into from minute one is not a "
            "launch that is starting, it is one that already ended.", "Paper trading"),

    # --- exit ---
    Setting("paper_stop_win_pct", "pct", config.PAPER_STOP_WIN_PCT, "Stop-win (%)",
            "Close as soon as the gain reaches this. ABOVE ZERO IT IS ON, and then the two settings "
            "below are ignored entirely - the two rules answer the same question in opposite ways, "
            "and running both would mean neither is being tested. 100 = a double, 0 = off, which "
            "leaves the hold-to-target rule in place. It is read against the price now, not the "
            "peak: exits are checked once a cycle, and a peak between two checks was never for sale.",
            "Exit"),
    Setting("paper_target_pct", "pct", config.PAPER_TARGET_PCT, "Hold until (%)",
            "IGNORED while Stop-win is above zero. Nothing closes the position below this - no "
            "trailing, no take-profit. 3000 = +3000%.", "Exit"),
    Setting("paper_giveback_pct", "pct", config.PAPER_GIVEBACK_PCT, "Give back above target (%)",
            "IGNORED while Stop-win is above zero. Past the target, close when the gain has given "
            "back this share of everything above it. With 3000 and 50: a peak of +5000% closes at "
            "+4000%, a peak of +10000% at +6500%.", "Exit"),
    Setting("paper_rug_exit", "bool", True, "Close when the pool is gone",
            "Not a stop-loss: holding a rugged token is not holding a position, it is holding "
            "nothing. Measured on the first day - two copies of the same meme pulled liquidity "
            "fifteen minutes after purchase, from $25,835 to zero, and the hold-to-+3000% rule "
            "rode both to nothing because the target was never going to arrive.", "Exit"),
    Setting("paper_rug_liquidity_usd", "usd", 250.0, "Pool considered gone below (US$)",
            "Liquidity under this, or a price at less than 1% of entry with nobody buying, is read "
            "as the pool being pulled rather than as a price move.", "Exit"),
    Setting("paper_stop_loss_pct", "pct", config.PAPER_STOP_LOSS_PCT, "Stop-loss (%)",
            "Typed as a FALL: 10 and -10 both close the position at -10%. 0 is off, which is the "
            "rule as stated - and since the target is almost never reached, a position with no "
            "stop and no time-stop has no exit at all. Unlike the stop-win, this one stays in "
            "force whatever else is set.", "Exit"),
    Setting("paper_time_stop_hours", "float", config.PAPER_TIME_STOP_HOURS, "Time-stop (hours)",
            "0 is off. The median Pons V2 launch trades for 1.4 hours and then stops existing.", "Exit"),

    # --- safety ---
    Setting("safety_min_liquidity_usd", "usd", 500.0, "Minimum liquidity (US$)",
            "Below this the pool is too thin to exit. Blocks the entry outright.", "Safety"),
    Setting("safety_block_on_suspect", "bool", False, "Refuse SUSPECT as well",
            "Off while the money is fictitious: honeypot.is does not cover Robinhood Chain, so "
            "nothing there could ever be studied. TURN THIS ON before any real money.", "Safety"),
]

BY_KEY = {d.key: d for d in DEFINITIONS}

# Every chain any source in this project can reach. A configured name outside
# this set is discarded rather than hunted for.
KNOWN_CHAINS = ("robinhood", "solana", "bnb", "base", "polygon", "ethereum", "arbitrum")


def ensure_schema(con) -> None:
    con.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    con.commit()


def _convert(definition: Setting, raw: str) -> Any:
    if definition.kind == "bool":
        return str(raw).strip().lower() in ("1", "true", "yes", "on")
    if definition.kind == "int":
        return int(float(raw))
    if definition.kind in ("float", "usd"):
        return float(raw)
    if definition.kind == "pct":
        return float(raw) / 100.0
    return str(raw).strip()


def _serialise(definition: Setting, value: Any) -> str:
    if definition.kind == "bool":
        return "true" if value else "false"
    if definition.kind == "pct":
        return str(float(value) * 100.0)
    return str(value)


def get(con, key: str) -> Any:
    """The effective value. Read this at the moment of use, never cache it."""
    definition = BY_KEY[key]
    ensure_schema(con)
    row = con.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    if row is None:
        return definition.default
    try:
        return _convert(definition, row["value"])
    except (TypeError, ValueError):
        return definition.default


def set(con, key: str, value: Any) -> Any:
    """`value` arrives as typed in the form (a pct as 50, not 0.5).

    The comma-to-dot swap exists so "1,5" can be typed for a decimal - and it
    applies ONLY to numbers. Applied to text it turned the chain list
    "robinhood,solana,bnb,base" into "robinhood.solana.bnb.base", the save
    reported success, the value looked plausible, and discovery stopped finding
    anything at all. The same failure this project is built against, this time
    written by me into the settings layer.
    """
    definition = BY_KEY[key]
    bruto = str(value).strip()
    if definition.kind in ("int", "float", "usd", "pct"):
        bruto = bruto.replace(",", ".")
    converted = _convert(definition, bruto)
    ensure_schema(con)
    con.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?)"
        " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, _serialise(definition, converted)),
    )
    con.commit()
    return converted


def set_many(con, valores: dict) -> dict:
    """Save a whole form, or none of it.

    Saving field by field meant one bad number left the configuration half
    changed: the stake already written, the stop-win not, and a single "error"
    on screen naming neither. A hunt then runs on a mixture nobody chose.

    Every value is converted first - which is where a bad one is found - and
    only then is anything written. The error names the field, because "could not
    convert string to float" in a form of twenty-four is not an error message.
    """
    convertidos = {}
    for chave, valor in valores.items():
        if chave not in BY_KEY:
            raise KeyError(f"{chave} is not a setting")
        definicao = BY_KEY[chave]
        bruto = str(valor).strip()
        if definicao.kind in ("int", "float", "usd", "pct"):
            bruto = bruto.replace(",", ".")
        try:
            convertidos[chave] = _convert(definicao, bruto)
        except (TypeError, ValueError):
            raise ValueError(f"{definicao.label}: {valor!r} is not a {definicao.kind}") from None

    ensure_schema(con)
    for chave, valor in convertidos.items():
        con.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (chave, _serialise(BY_KEY[chave], valor)),
        )
    con.commit()
    return convertidos


def chains(con) -> tuple[str, ...]:
    """The chains to hunt, with anything unrecognisable thrown away.

    A stored value naming no known chain is not a configuration, it is
    corruption - and it already happened: a comma-to-dot swap turned the list
    into a single chain called "robinhood.solana.bnb.base", discovery quietly
    found nothing for hours, and no error was raised anywhere. Falling back to
    the default is not politeness, it is refusing to run silently on garbage.
    """
    bruto = get(con, "chains")
    pedidas = tuple(c.strip().lower() for c in str(bruto).split(",") if c.strip())
    validas = tuple(c for c in pedidas if c in KNOWN_CHAINS)
    return validas or config.CHAINS


def for_form(con) -> list[dict]:
    """Definitions plus current values, the way the dashboard renders them."""
    saida = []
    for d in DEFINITIONS:
        valor = get(con, d.key)
        if d.kind == "pct":
            valor = round(valor * 100.0, 6)
        saida.append({
            "key": d.key, "kind": d.kind, "label": d.label, "help": d.help,
            "group": d.group, "value": valor,
            "default": (d.default * 100.0 if d.kind == "pct" else d.default),
        })
    return saida
