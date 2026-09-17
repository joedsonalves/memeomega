"""What an open position is worth, and what closes it.

Every test here is a position that misbehaved in the live database: one frozen
behind a price it kept refusing, one nobody could price at all while the screen
showed the change it had when it was last readable, and the exit rule that has
to be a switch rather than another layer.
"""

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from omega import paper, settings as cfg, store  # noqa: E402


def _con():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(store.ESQUEMA)
    cfg.ensure_schema(con)
    paper.ensure_schema(con)
    return con


def _posicao(con, entry=1.0, peak=None, opened_at_ms=None):
    con.execute(
        "INSERT INTO paper_positions (chain, address, symbol, quantity, entry_price_usd, cost_usd,"
        " peak_price_usd, opened_at_ms) VALUES ('bnb','0xaaa','TEST',1000,?,1,?,?)",
        (entry, peak if peak is not None else entry, opened_at_ms or store.now_ms()),
    )
    con.commit()
    return con.execute("SELECT * FROM paper_positions WHERE id = 1").fetchone()


def test_a_price_that_was_refused_is_not_written_as_a_fresh_one():
    """The frozen change, in one assertion.

    A refused reading used to be stored back as a snapshot carrying the current
    time, so the dashboard showed a price that had not moved in four hours and
    labelled it "just now". A miss records the note and nothing else - no
    snapshot row, no new timestamp.
    """
    con = _con()
    posicao = _posicao(con, entry=0.0002)

    paper.price_missed(con, posicao, 5.8e-10, "refused a 400,000x price jump")
    depois = con.execute("SELECT * FROM paper_positions WHERE id = 1").fetchone()

    assert depois["last_price_at_ms"] is None, "a miss must not look like a reading"
    assert depois["pending_price_usd"] == 5.8e-10
    assert "refused" in depois["price_note"]
    assert con.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] == 0


def test_a_price_that_was_believed_carries_its_own_time():
    con = _con()
    posicao = _posicao(con, entry=0.0002)
    paper.price_missed(con, posicao, 5.8e-10, "refused")

    posicao = con.execute("SELECT * FROM paper_positions WHERE id = 1").fetchone()
    pico = paper.price_seen(con, posicao, 0.0009, {"sources": ["dexscreener"], "price_usd": 0.0009})

    depois = con.execute("SELECT * FROM paper_positions WHERE id = 1").fetchone()
    assert pico == 0.0009 and depois["peak_price_usd"] == 0.0009
    assert depois["last_price_usd"] == 0.0009
    assert depois["last_price_at_ms"] is not None
    assert depois["price_note"] is None and depois["pending_price_usd"] is None, \
        "a reading that arrived clears the note explaining why one had not"
    assert con.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] == 1


def test_the_reference_for_belief_is_the_last_price_not_the_peak():
    """A position that multiplied and came back is nowhere near its own peak.

    Measured against the peak, every later reading looked like a wild jump and
    was refused - so the position froze exactly when it started moving, which is
    the only time it matters.
    """
    entrada, pico, agora = 1.0, 100.0, 1.4

    # against the peak this ordinary move reads as a 71x fall and is refused
    preco, recusa = paper.believable_price({"prices": {"dexscreener": agora}}, pico)
    assert preco is None and recusa

    # against the last believed price it is what it is: +40%
    preco, recusa = paper.believable_price({"prices": {"dexscreener": agora}}, entrada)
    assert preco == agora and recusa is None


def test_stop_win_replaces_the_hold_to_target_rule():
    """Above zero it is on, and then target and give-back are not consulted."""
    con = _con()
    posicao = _posicao(con, entry=1.0)

    cfg.set(con, "paper_target_pct", "3000")     # +3000%, effectively never
    cfg.set(con, "paper_giveback_pct", "50")
    cfg.set(con, "paper_stop_win_pct", "0")

    # off: a double does nothing, because the stated rule holds to the target
    assert paper.exit_reason(con, posicao, 2.0, 2.0) is None

    cfg.set(con, "paper_stop_win_pct", "100")    # +100%
    motivo = paper.exit_reason(con, posicao, 2.0, 2.0)
    assert motivo and "stop-win" in motivo

    # below it, nothing closes - and the give-back floor is not consulted
    # either, even though the peak is far above the price now
    assert paper.exit_reason(con, posicao, 1.5, 9.0) is None


def test_stop_win_reads_the_price_now_not_the_peak():
    """Exits are checked once a cycle; a peak between two checks was never for sale."""
    con = _con()
    posicao = _posicao(con, entry=1.0)
    cfg.set(con, "paper_stop_win_pct", "100")

    assert paper.exit_reason(con, posicao, 1.2, 5.0) is None, \
        "the peak touched +400% between checks is not a price anyone could take"
    assert paper.exit_reason(con, posicao, 2.0, 5.0) is not None


def test_stop_loss_and_time_stop_still_apply_with_stop_win_on():
    """The stop-win replaces the target pair, not the protections."""
    con = _con()
    posicao = _posicao(con, entry=1.0, opened_at_ms=store.now_ms() - 5 * 3_600_000)
    cfg.set(con, "paper_stop_win_pct", "100")

    cfg.set(con, "paper_stop_loss_pct", "-80")
    motivo = paper.exit_reason(con, posicao, 0.1, 1.0)
    assert motivo and "stop-loss" in motivo

    cfg.set(con, "paper_stop_loss_pct", "0")
    cfg.set(con, "paper_time_stop_hours", "1")
    motivo = paper.exit_reason(con, posicao, 1.1, 1.1)
    assert motivo and "time-stop" in motivo


def test_an_older_database_gains_the_price_columns_with_its_last_price():
    """The upgrade must not make every open position read as never priced.

    That is the same symptom as the bug being fixed, and it would have been
    reported as one.
    """
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(store.ESQUEMA)
    con.executescript(
        """
        CREATE TABLE paper_positions (
          id INTEGER PRIMARY KEY AUTOINCREMENT, chain TEXT NOT NULL, address TEXT NOT NULL,
          symbol TEXT, quantity REAL NOT NULL, entry_price_usd REAL NOT NULL, cost_usd REAL NOT NULL,
          gas_paid_usd REAL NOT NULL DEFAULT 0, peak_price_usd REAL, opened_at_ms INTEGER NOT NULL,
          closed_at_ms INTEGER, open_reason TEXT
        );
        INSERT INTO paper_positions (chain, address, quantity, entry_price_usd, cost_usd, opened_at_ms)
        VALUES ('bnb','0xaaa',1000,0.0002,1,1);
        """
    )
    con.execute(
        "INSERT INTO snapshots (chain, address, taken_at_ms, source, payload)"
        " VALUES ('bnb','0xaaa',1700,'dexscreener','{\"price_usd\": 0.00031}')"
    )
    con.commit()

    paper.ensure_schema(con)

    linha = con.execute("SELECT * FROM paper_positions WHERE id = 1").fetchone()
    assert linha["last_price_usd"] == 0.00031
    assert linha["last_price_at_ms"] == 1700


def test_a_position_is_priced_the_moment_it_opens():
    """Otherwise the row reads "no price" until the next cycle - the same
    symptom as the freeze it sits next to, for two minutes, on every entry."""
    from omega import safety
    from omega.vitals import Candle, measure

    minuto = 60_000
    nasceu = store.now_ms() - 10 * minuto
    base = (nasceu // minuto) * minuto
    serie = [Candle(ts_ms=base + m * minuto, close=1.0 + m * 0.5, volume=3000.0) for m in range(6)]
    vitais = measure(serie, nasceu, source="dexscreener")

    con = _con()
    limpo = safety.Safety().add("liquidity", safety.CLEAN, "$9,000")
    decisao = paper.maybe_enter(con, "bnb", "0xAAA", "TEST", vitais, limpo,
                                {"price_usd": 3.5, "liquidity_usd": 9000.0})
    assert decisao.taken, decisao.reason

    linha = con.execute("SELECT * FROM paper_positions WHERE id = 1").fetchone()
    assert linha["last_price_usd"] == 3.5, "the market price, not the price paid"
    assert linha["last_price_at_ms"] is not None
    # the gap between the two is the friction, and it is real from second one
    assert linha["entry_price_usd"] > linha["last_price_usd"]


def test_the_exit_queue_prices_the_perishable_first():
    """Newest-first spent two minutes on tokens that had already rugged.

    The walk takes about two minutes of sequential network calls, so a place in
    this queue is time a gain has to survive before anybody looks at it. The
    position at -96% will still be at -96% at the end of it.
    """
    con = _con()
    con.executemany(
        "INSERT INTO paper_positions (chain, address, symbol, quantity, entry_price_usd, cost_usd,"
        " last_price_usd, last_price_at_ms, opened_at_ms) VALUES ('bnb',?,?,1000,1.0,1,?,1,?)",
        [
            ("0xa", "RUGGED", 0.04, 500),      # -96%, and it will stay there
            ("0xb", "WINNER", 1.68, 400),      # +68%, and it will not
            ("0xc", "NEWEST", 0.995, 900),     # flat, opened last
            ("0xd", "UNREADABLE", None, 300),  # nobody can price it at all
        ],
    )
    con.commit()

    fila = [p["symbol"] for p in paper.exit_queue(con)]
    assert fila == ["WINNER", "NEWEST", "RUGGED", "UNREADABLE"]
    # and the table itself still reads newest first, which is a different job
    assert [p["symbol"] for p in paper.open_positions(con)][0] == "NEWEST"


def test_a_stop_loss_typed_as_a_positive_number_still_protects():
    """It was saved as +10 from the dashboard and `stop < 0` was False.

    The protection sat on the screen with a number next to it and did nothing,
    which is the failure this project exists to refuse: silence that reads as
    safety.
    """
    con = _con()
    posicao = _posicao(con, entry=1.0)

    cfg.set(con, "paper_stop_loss_pct", "10")
    motivo = paper.exit_reason(con, posicao, 0.85, 1.0)
    assert motivo and "stop-loss" in motivo

    cfg.set(con, "paper_stop_loss_pct", "-10")
    assert paper.exit_reason(con, posicao, 0.85, 1.0) == motivo, "the sign must not change the meaning"

    # above the line nothing fires, and zero is still off
    assert paper.exit_reason(con, posicao, 0.95, 1.0) is None
    cfg.set(con, "paper_stop_loss_pct", "0")
    assert paper.exit_reason(con, posicao, 0.01, 1.0) is None


def test_the_fast_pass_updates_the_position_without_burying_the_record():
    """Twelve positions priced every five seconds is 200,000 rows a day.

    The position must learn the new price - that is what the exit rule and the
    dashboard read - but the research record is not a polling log, so the row in
    `snapshots` is written once a cycle and not once every five seconds.
    """
    con = _con()
    posicao = _posicao(con, entry=1.0)
    leitura = {"sources": ["dexscreener"], "price_usd": 1.5, "prices": {"dexscreener": 1.5}}

    for _ in range(4):
        posicao = con.execute("SELECT * FROM paper_positions WHERE id = 1").fetchone()
        paper.price_seen(con, posicao, 1.5, leitura, record=False)

    depois = con.execute("SELECT * FROM paper_positions WHERE id = 1").fetchone()
    assert depois["last_price_usd"] == 1.5, "the position always learns the price"
    assert depois["peak_price_usd"] == 1.5
    assert depois["last_price_at_ms"] is not None
    assert con.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] == 0

    paper.price_seen(con, depois, 1.6, leitura)
    assert con.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] == 1, \
        "the cycle still writes one"


def test_two_readings_of_one_token_stay_two():
    """Averaging them would throw away the only thing that settles a wild move.

    `believable_price` believes a violent move when two sources say it in the
    same instant. Merging the chain's price into DexScreener's by overwriting
    would leave one number and one source, and the move would be refused for a
    cycle - exactly when it matters most.
    """
    from omega.runner import merge_reading

    dex = {"sources": ["dexscreener"], "prices": {"dexscreener": 1.0}, "price_usd": 1.0,
           "liquidity_usd": 9000.0, "buys_5m": 12, "sells_5m": 4}
    rede = {"sources": ["robinhood-rpc"], "prices": {"robinhood-rpc": 1.04},
            "price_usd": 1.04, "swaps_1m": 9}

    junto = merge_reading(dex, rede)
    assert junto["prices"] == {"dexscreener": 1.0, "robinhood-rpc": 1.04}
    assert junto["sources"] == ["dexscreener", "robinhood-rpc"]
    assert junto["price_usd"] == 1.04, "the chain is the fresher of the two"
    assert junto["liquidity_usd"] == 9000.0, "and what only DexScreener knows survives"

    # either one alone is still a reading
    assert merge_reading(dex, {}) == dex
    assert merge_reading({}, rede)["price_usd"] == 1.04
    assert merge_reading({}, {}) == {}


def test_a_violent_move_confirmed_by_the_chain_is_believed_at_once():
    """The whole reason the two readings are kept apart."""
    from omega.runner import merge_reading

    ultimo = 0.0002
    caiu = 5.8e-10
    dex = {"sources": ["dexscreener"], "prices": {"dexscreener": caiu}, "price_usd": caiu}

    sozinho, recusa = paper.believable_price(dex, ultimo)
    assert sozinho is None and recusa, "one source is not enough, as before"

    rede = {"sources": ["robinhood-rpc"], "prices": {"robinhood-rpc": caiu * 1.02},
            "price_usd": caiu * 1.02}
    preco, recusa = paper.believable_price(merge_reading(dex, rede), ultimo)
    assert preco is not None and recusa is None, "two sources in the same instant settle it"


def test_a_deposit_is_not_a_profit():
    """Paying money in must move `paid in` by the same amount.

    The dashboard reads profit as equity minus what was started with, so a
    $9,900 top-up recorded as cash alone would show up as $9,900 of winnings -
    the simulation congratulating itself for money it was handed. This is the
    whole reason funding is a script and not an UPDATE typed by hand.
    """
    from scripts.fund_paper import deposit

    con = _con()
    antes = paper.wallet(con)
    assert antes["cash_usd"] == antes["started_usd"]

    deposit(con, 9900.0)

    depois = paper.wallet(con)
    assert depois["cash_usd"] == antes["cash_usd"] + 9900.0
    assert depois["started_usd"] == antes["started_usd"] + 9900.0
    lucro = (depois["cash_usd"] + depois["cost_in_positions_usd"]) - depois["started_usd"]
    assert abs(lucro) < 1e-9, "a deposit must leave the profit exactly where it was"


def test_an_empty_wallet_is_reported_and_a_refilled_one_is_not_alarming():
    """Out of cash looks exactly like a night when nothing qualified.

    One is the filters working; the other is a study that has stopped
    collecting while still writing rows. And a refusal from an hour ago with
    money in the wallet now is history - a warning that does not look at the
    present is noise, and noise is how the real ones stop being read.
    """
    from omega import review

    con = _con()
    cfg.set(con, "paper_stake_usd", "4")
    con.execute("INSERT INTO paper_skips (chain,address,at_ms,reason,detail)"
                " VALUES ('bnb','0xa',?,'out of cash','{}')", (store.now_ms(),))
    con.execute("UPDATE paper_wallet SET cash_usd = 0")
    con.commit()

    achados = review.the_money_ran_out(con)
    assert achados and achados[0].level == review.CRITICAL
    assert "ran out of money" in achados[0].title
    assert "fund_paper" in achados[0].detail, "say how to fix it, in the place that reports it"

    con.execute("UPDATE paper_wallet SET cash_usd = 10000")
    con.commit()
    depois = review.the_money_ran_out(con)
    assert depois and depois[0].level == review.NOTE, "funded is not a crisis"

    # and a wallet that is merely thin warns without shouting
    con.execute("DELETE FROM paper_skips")
    con.execute("UPDATE paper_wallet SET cash_usd = 9")
    con.commit()
    magra = review.the_money_ran_out(con)
    assert magra and magra[0].level == review.WARNING


def test_a_launch_nobody_can_resolve_does_not_hold_up_the_queue():
    """`ORDER BY born_at_ms LIMIT 5` is the same five every cycle, forever.

    Measured in the live database: 35 matured launches waiting, the five oldest
    unresolvable, and the thirty behind them never reached. A failure that is
    not written down is a failure that repeats.
    """
    con = _con()
    agora = store.now_ms()
    velho = agora - 48 * 3_600_000

    for i in range(8):
        con.execute("INSERT INTO launches (chain,address,symbol,born_at_ms,first_seen_ms,seen_by)"
                    " VALUES ('bnb',?,?,?,?,'[]')", (f"0x{i}", f"T{i}", velho + i * 1000, agora))
        con.execute("INSERT INTO vitals (chain,address,taken_at_ms,no_data,payload)"
                    " VALUES ('bnb',?,?,0,'{}')", (f"0x{i}", agora))
    con.commit()

    fila = store.pending_outcomes(con, agora - 24 * 3_600_000, limit=3)
    assert [l["symbol"] for l in fila] == ["T0", "T1", "T2"], "oldest first, as before"

    for l in fila:
        store.record_outcome_miss(con, l["chain"], l["address"], "nobody serves candles")

    seguinte = store.pending_outcomes(con, agora - 24 * 3_600_000, limit=3)
    assert [l["symbol"] for l in seguinte] == ["T3", "T4", "T5"], \
        "the ones that just failed must not be tried again immediately"

    # a launch never tried outranks one that failed an hour ago, so the queue
    # works through the backlog before coming back round
    for l in seguinte:
        store.record_outcome_miss(con, l["chain"], l["address"], "nobody serves candles")
    ultimos = store.pending_outcomes(con, agora - 24 * 3_600_000, limit=3)
    assert [l["symbol"] for l in ultimos] == ["T6", "T7"], "the never-tried ones are reached at last"

    # and after the back-off the failures come round again rather than being
    # abandoned - once nothing untried is left, oldest first decides again
    for l in ultimos:
        store.record_outcome_miss(con, l["chain"], l["address"], "nobody serves candles")
    con.execute("UPDATE outcome_misses SET last_try_ms = ?", (agora - 2 * 3_600_000,))
    con.commit()
    voltaram = store.pending_outcomes(con, agora - 24 * 3_600_000, limit=3)
    assert [l["symbol"] for l in voltaram] == ["T0", "T1", "T2"]
    assert con.execute("SELECT tries FROM outcome_misses WHERE address='0x0'").fetchone()[0] == 1


def test_the_exit_is_charged_the_friction_the_pool_implies():
    """The entry always used real liquidity. The exit passed None and paid 5%.

    Measured on the closed trades: three-to-five-dollar orders against pools of
    twenty to ninety thousand, where the impact is 0.001% to 0.004%. Charged
    five percent - a thousand times over - and $8.93 came off $169.61 of exits
    on a hundred-dollar bankroll. The one number this project exists to produce
    was being reduced by a placeholder.
    """
    con = _con()
    posicao = _posicao(con, entry=1.0)   # 1000 units

    fundo = paper.close(con, posicao, 1.0, "test", {"liquidity_usd": 50_000.0})

    posicao2 = _posicao(con, entry=1.0)
    con.execute("UPDATE paper_positions SET id = 2 WHERE rowid = last_insert_rowid()")
    cego = paper.close(con, con.execute("SELECT * FROM paper_positions WHERE closed_at_ms IS NULL"
                                        " LIMIT 1").fetchone(), 1.0, "test", None)

    assert fundo["received_usd"] > cego["received_usd"], \
        "a deep pool must not be charged like an unknown one"
    # $1,000 of stock into a $50,000 pool is 1% of impact, not 5%
    assert 0.98 < fundo["received_usd"] / 1000 < 0.995
    assert cego["received_usd"] / 1000 < 0.95, "unknown liquidity still assumes the worst"


def test_a_settings_form_saves_all_of_it_or_none_of_it():
    """One bad field left the configuration half changed, and the screen said
    only "error" - naming neither what failed nor what had already been written.

    A hunt then runs on a mixture nobody chose.
    """
    con = _con()
    antes = {k: cfg.get(con, k) for k in ("paper_stake_usd", "paper_stop_win_pct")}

    try:
        cfg.set_many(con, {"paper_stake_usd": "7", "paper_max_positions": "abc",
                           "paper_stop_win_pct": "50"})
    except ValueError as erro:
        assert "Maximum open positions" in str(erro), "the error must name the field"
        assert "abc" in str(erro)
    else:
        raise AssertionError("a form with a bad number must not save")

    for chave, valor in antes.items():
        assert cfg.get(con, chave) == valor, f"{chave} must not have moved"

    # and a good form saves every field of it
    gravados = cfg.set_many(con, {"paper_stake_usd": "7", "paper_stop_win_pct": "50"})
    assert gravados == {"paper_stake_usd": 7.0, "paper_stop_win_pct": 0.5}
    assert cfg.get(con, "paper_stake_usd") == 7.0
    assert cfg.get(con, "paper_stop_win_pct") == 0.5

    # "1,5" is still a decimal, and a chain list is still not a number
    cfg.set_many(con, {"paper_min_peak_multiple": "1,5", "chains": "base,solana"})
    assert cfg.get(con, "paper_min_peak_multiple") == 1.5
    assert cfg.chains(con) == ("base", "solana")


def test_one_sale_gets_one_timestamp():
    """The position and the trade that closed it must agree about when.

    They were each given their own `now_ms()`, so they landed a millisecond or
    two apart. Joining them on time - the obvious way to ask what a sale cost -
    silently matched 69 of 196 sales, and every per-chain return computed that
    way was wrong without looking wrong.
    """
    con = _con()
    posicao = _posicao(con, entry=1.0)
    paper.close(con, posicao, 1.5, "test", {"liquidity_usd": 50_000.0})

    fechada = con.execute("SELECT closed_at_ms FROM paper_positions WHERE id = 1").fetchone()
    venda = con.execute("SELECT at_ms FROM paper_trades WHERE side='sell'").fetchone()
    assert fechada["closed_at_ms"] == venda["at_ms"]

    juntou = con.execute(
        "SELECT COUNT(*) FROM paper_positions p JOIN paper_trades t"
        " ON t.chain=p.chain AND t.address=p.address AND t.side='sell' AND t.at_ms=p.closed_at_ms"
    ).fetchone()[0]
    assert juntou == 1, "joining a position to its own sale must not miss"
