"""The Jupiter Perps adapter's safety core, offline: no network, no real key.

The point of these tests is the vetting. Jupiter's API builds the transaction and a stolen key
here CAN move funds, so the adapter must refuse to sign anything that is not exactly the order it
asked for. Each test builds a Solana transaction the way Jupiter would (or a tampered one) and
checks that ``_vet`` accepts the good one and refuses every bad one.

Transactions are built with the legacy message compiler reused from the Phoenix tests, which
exercises the same decode -> resolve -> vet path (a separate test covers the versioned/lookup
path). A fake signer stands in for ed25519 so no crypto library is needed.
"""
import hashlib

import pytest

from dashboard.adapters import AdapterError, build
from dashboard.adapters import jupiter_perps as J
from dashboard.adapters import phoenix as px

SEED, PUB = bytes(range(32)), bytes(range(32, 64))
WALLET = px.b58encode(PUB)
KEY_TEXT = px.b58encode(SEED + PUB)
STRANGER = px.b58encode(b"\x55" * 32)
BLOCKHASH = px.b58encode(b"\x09" * 32)
COUNTER = 777
MARK = 58.0                                      # the mocked independent SOL mark

SOL_CUST, SOL_MINT, _ = J.ASSETS["SOL"]


class FakeSigner:
    def __init__(self, seed, public=None):
        self.public = public if public is not None else bytes(32)

    def sign(self, message):
        return b"\x07" * 64


@pytest.fixture(autouse=True)
def _no_crypto(monkeypatch):
    monkeypatch.setattr(J, "Signer", FakeSigner)
    monkeypatch.setattr(J.provider, "mark",
                        lambda sym: {"SOL": MARK, "ETH": 1473.0, "BTC": 48000.0}[J.market_symbol(sym)])


def make(secret=None):
    return build({"kind": "jupiter_perps"},
                 secret or {"api_key": WALLET, "secret": KEY_TEXT})


# ---- borsh helpers ---------------------------------------------------------

def _u64(n):
    return list(int(n).to_bytes(8, "little"))


def _opt(val):
    return [0] if val is None else [1] + _u64(val)


def _optb(val):
    return [0] if val is None else [1, 1 if val else 0]


def increase_data(size, coll, side, counter=COUNTER, limit=None, min_out=None):
    if limit is None:                            # a price limit within the slippage band
        limit = MARK * 1.005 if side == J.LONG else MARK * 0.995
    return (list(J.IX_INCREASE) + _u64(size) + _u64(coll) + [side] + _u64(J.to_usd(limit))
            + _opt(min_out) + _u64(counter))


def decrease_data(size, side, counter=COUNTER, entire=True, limit=None, min_out=None):
    if limit is None:                            # close a long = sell (low), close a short = buy (high)
        limit = MARK * 0.995 if side == J.LONG else MARK * 1.005
    return (list(J.IX_DECREASE) + _u64(0) + _u64(size) + _u64(J.to_usd(limit))
            + _opt(min_out) + _optb(entire) + _u64(counter))


def trigger_data(trigger_usd, above, side_entire=True, counter=COUNTER, rtype=J.TRIGGER,
                 slip=None, min_out=None):
    slip_raw = None if slip is None else J.to_usd(slip)
    return (list(J.IX_DECREASE2) + _u64(0) + _u64(0) + [rtype] + _opt(slip_raw) + _opt(min_out)
            + _opt(trigger_usd) + _optb(above) + _optb(side_entire) + _u64(counter))


def key(pk, signer=False, writable=False):
    return {"pubkey": pk, "isSigner": signer, "isWritable": writable}


def ix(program, keys, data):
    return {"programId": program, "keys": keys, "data": data}


def tx_bytes(payer, instructions):
    msg = px.compile_message(payer, instructions, BLOCKHASH)
    n = msg[0]                                   # numRequiredSignatures
    return px.compact_u16(n) + b"\x00" * 64 * n + msg


def cu_price(micro=5000):
    return ix(J.COMPUTE_BUDGET, [], [3] + list(int(micro).to_bytes(8, "little")))


# ---- building a well-formed increase --------------------------------------

def increase_ix(side=J.LONG, counter=COUNTER, data=None, pos=None,
                in_mint=None, tamper=None):
    coll_cust = SOL_CUST if side == J.LONG else J.USDC_CUSTODY
    in_mint = in_mint or (SOL_MINT if side == J.LONG else J.USDC_MINT)
    pos = pos or J.position_pda(WALLET, SOL_CUST, coll_cust, side)
    preq = J.position_request_pda(pos, counter, J.INCREASE)
    keys = [
        key(WALLET, True, True), key(J.ata(WALLET, in_mint), False, True),
        key(J.PERPETUALS), key(J.JLP_POOL), key(pos, False, True),
        key(preq, False, True), key(J.ata(preq, in_mint), False, True),
        key(SOL_CUST), key(coll_cust), key(in_mint), key(STRANGER),        # referral: free slot
        key(J.TOKEN_PROGRAM), key(J.ATA_PROGRAM), key(J.SYSTEM_PROGRAM),
        key(J.EVENT_AUTHORITY), key(J.PERP_PROGRAM)]
    if tamper:
        tamper(keys)
    size = J.to_usd(10)
    return ix(J.PERP_PROGRAM, keys, data or increase_data(size, 100_000_000, side, counter))


def want_entry(side=J.LONG, coll_max=100_000_000, legs=None, size_max=20):
    return {"asset": "SOL", "side": side, "legs": legs or {"sl": 40.0}, "slippage_bps": 100,
            "collateral_max": coll_max, "size_usd_max": J.to_usd(size_max)}


def ata_create(owner, mint):
    keys = [key(WALLET, True, True), key(J.ata(owner, mint), False, True),
            key(owner), key(mint), key(J.SYSTEM_PROGRAM), key(J.TOKEN_PROGRAM)]
    return ix(J.ATA_PROGRAM, keys, [1])          # CreateIdempotent


# ---- happy paths -----------------------------------------------------------

def test_entry_short_with_stop_and_target_passes():
    a = make()
    pos = J.position_pda(WALLET, SOL_CUST, J.USDC_CUSTODY, J.SHORT)
    legs = {"sl": 70.0, "tp": 40.0}
    instr = [cu_price(), increase_ix(side=J.SHORT), trigger_ix("sl", J.SHORT), trigger_ix("tp", J.SHORT)]
    a._vet(J.Tx(tx_bytes(WALLET, instr)), "entry", want_entry(side=J.SHORT, legs=legs))


def test_entry_long_with_sol_wrap_passes():
    a = make()
    wsol = J.ata(WALLET, SOL_MINT)
    wrap = ix(J.SYSTEM_PROGRAM, [key(WALLET, True, True), key(wsol, False, True)],
              list((2).to_bytes(4, "little")) + _u64(100_000_000))
    sync = ix(J.TOKEN_PROGRAM, [key(wsol, False, True)], [17])
    preq = J.position_request_pda(J.position_pda(WALLET, SOL_CUST, SOL_CUST, J.LONG), COUNTER, J.INCREASE)
    instr = [cu_price(), wrap, sync, ata_create(preq, SOL_MINT), increase_ix(side=J.LONG)]
    a._vet(J.Tx(tx_bytes(WALLET, instr)), "entry", want_entry(side=J.LONG))


def test_close_passes():
    a = make()
    instr = [cu_price(), decrease_ix(J.LONG)]
    a._vet(J.Tx(tx_bytes(WALLET, instr)), "close",
           {"asset": "SOL", "side": J.LONG, "legs": {}, "slippage_bps": J.CLOSE_SLIPPAGE_BPS})


# ---- the trigger / decrease instruction builders ---------------------------

def trigger_ix(kind, side, counter=COUNTER, data=None):
    coll_cust = SOL_CUST if side == J.LONG else J.USDC_CUSTODY
    recv = SOL_MINT if side == J.LONG else J.USDC_MINT
    pos = J.position_pda(WALLET, SOL_CUST, coll_cust, side)
    preq = J.position_request_pda(pos, counter, J.DECREASE)
    above = (side == J.SHORT) if kind == "sl" else (side == J.LONG)
    price = {"sl": {J.LONG: 40.0, J.SHORT: 70.0}, "tp": {J.LONG: 70.0, J.SHORT: 40.0}}[kind][side]
    keys = [
        key(WALLET, True, True), key(J.ata(WALLET, recv), False, True),
        key(J.PERPETUALS), key(J.JLP_POOL), key(pos),
        key(preq, False, True), key(J.ata(preq, recv), False, True),
        key(SOL_CUST), key(STRANGER), key(STRANGER),           # doves + pythnet price (read-only)
        key(coll_cust), key(recv), key(STRANGER),              # referral
        key(J.TOKEN_PROGRAM), key(J.ATA_PROGRAM), key(J.SYSTEM_PROGRAM),
        key(J.EVENT_AUTHORITY), key(J.PERP_PROGRAM)]
    return ix(J.PERP_PROGRAM, keys, data or trigger_data(J.to_usd(price), above, counter=counter))


def decrease_ix(side, counter=COUNTER, data=None, tamper=None):
    coll_cust = SOL_CUST if side == J.LONG else J.USDC_CUSTODY
    recv = SOL_MINT if side == J.LONG else J.USDC_MINT
    pos = J.position_pda(WALLET, SOL_CUST, coll_cust, side)
    preq = J.position_request_pda(pos, counter, J.DECREASE)
    keys = [
        key(WALLET, True, True), key(J.ata(WALLET, recv), False, True),
        key(J.PERPETUALS), key(J.JLP_POOL), key(pos),
        key(preq, False, True), key(J.ata(preq, recv), False, True),
        key(SOL_CUST), key(coll_cust), key(recv), key(STRANGER),   # referral
        key(J.TOKEN_PROGRAM), key(J.ATA_PROGRAM), key(J.SYSTEM_PROGRAM),
        key(J.EVENT_AUTHORITY), key(J.PERP_PROGRAM)]
    if tamper:
        tamper(keys)
    return ix(J.PERP_PROGRAM, keys, data or decrease_data(J.to_usd(10), side, counter=counter))


# ---- refusals --------------------------------------------------------------

def vet_entry(instr, want=None):
    make()._vet(J.Tx(tx_bytes(WALLET, instr)), "entry", want or want_entry())


def test_refuses_foreign_program():
    evil = ix(px.b58encode(b"\x42" * 32), [key(WALLET, True, True)], [1, 2, 3])
    with pytest.raises(AdapterError, match="not one this adapter allows"):
        vet_entry([increase_ix(), evil])


def test_refuses_foreign_position_account():
    def swap_pos(keys):
        keys[4] = key(STRANGER, False, True)
    with pytest.raises(AdapterError, match="position"):
        vet_entry([increase_ix(tamper=swap_pos)])


def test_refuses_extra_signer():
    evil = ix(J.COMPUTE_BUDGET, [key(STRANGER, True, False)], [2] + list((1).to_bytes(4, "little")))
    with pytest.raises(AdapterError, match="signatures|signer"):
        vet_entry([increase_ix(), evil])


def test_refuses_wrong_fee_payer():
    # only the stranger signs, and it is the fee payer: the trading wallet is not the sole signer
    instr = [increase_ix(tamper=lambda k: k.__setitem__(0, key(STRANGER, True, True)))]
    with pytest.raises(AdapterError, match="sole signer|fee payer"):
        make()._vet(J.Tx(tx_bytes(STRANGER, instr)), "entry", want_entry())


def test_refuses_collateral_over_ceiling():
    data = increase_data(J.to_usd(10), 100_000_001, J.LONG)
    with pytest.raises(AdapterError, match="more than|deposits"):
        vet_entry([increase_ix(data=data)], want_entry(coll_max=100_000_000))


def test_refuses_internal_swap():
    data = increase_data(J.to_usd(10), 100_000_000, J.LONG, min_out=1)
    with pytest.raises(AdapterError, match="internal swap"):
        vet_entry([increase_ix(data=data)])


def test_refuses_wrong_side():
    data = increase_data(J.to_usd(10), 100_000_000, J.SHORT)
    with pytest.raises(AdapterError, match="wrong side"):
        vet_entry([increase_ix(data=data)])        # want says LONG


def test_refuses_oversized_position():
    data = increase_data(J.to_usd(999), 100_000_000, J.LONG)
    with pytest.raises(AdapterError, match="more than"):
        vet_entry([increase_ix(data=data)])


def test_refuses_leftover_bytes():
    data = increase_data(J.to_usd(10), 100_000_000, J.LONG) + [0]
    with pytest.raises(AdapterError, match="more data bytes"):
        vet_entry([increase_ix(data=data)])


def test_refuses_foreign_sol_transfer():
    # its own destination: an account is writable for the whole transaction, so reusing the
    # referral's STRANGER would trip the read-only referral check before this one
    elsewhere = px.b58encode(b"\x77" * 32)
    evil = ix(J.SYSTEM_PROGRAM, [key(WALLET, True, True), key(elsewhere, False, True)],
              list((2).to_bytes(4, "little")) + _u64(1))
    with pytest.raises(AdapterError, match="trading wallet's own account"):
        vet_entry([increase_ix(side=J.SHORT), evil], want_entry(side=J.SHORT))


def test_refuses_foreign_ata_owner():
    with pytest.raises(AdapterError, match="not the wallet or this order"):
        vet_entry([increase_ix(), ata_create(STRANGER, J.USDC_MINT)])


def test_refuses_compute_budget_over_cap():
    with pytest.raises(AdapterError, match="compute-budget"):
        vet_entry([increase_ix(), cu_price(J.MAX_CU_PRICE + 1)])


def test_refuses_unknown_perp_instruction():
    bad = ix(J.PERP_PROGRAM, increase_ix().get("keys"), list(hashlib.sha256(b"global:evil").digest()[:8]))
    with pytest.raises(AdapterError, match="does not allow"):
        vet_entry([bad])


def test_refuses_decrease_in_entry():
    with pytest.raises(AdapterError, match="decrease instruction"):
        vet_entry([increase_ix(), decrease_ix(J.LONG)])


def test_refuses_trigger_at_wrong_price():
    bad = trigger_ix("sl", J.LONG, data=trigger_data(J.to_usd(999.0), False))
    with pytest.raises(AdapterError, match="stop or target"):
        vet_entry([increase_ix(), bad])


# ---- gap 1: caps and counts across the whole transaction -------------------

def test_refuses_two_increases():
    instr = [increase_ix(counter=1), increase_ix(counter=2)]
    with pytest.raises(AdapterError, match="exactly one increase"):
        vet_entry(instr, want_entry(coll_max=300_000_000, size_max=100))


def test_refuses_two_stops():
    instr = [increase_ix(), trigger_ix("sl", J.LONG, counter=1), trigger_ix("sl", J.LONG, counter=2)]
    with pytest.raises(AdapterError, match="two sl"):
        vet_entry(instr)


def test_refuses_summed_collateral_over_cap():
    instr = [increase_ix(counter=1, data=increase_data(J.to_usd(5), 60_000_000, J.LONG, counter=1)),
             increase_ix(counter=2, data=increase_data(J.to_usd(5), 60_000_000, J.LONG, counter=2))]
    with pytest.raises(AdapterError, match="in total, more than"):
        vet_entry(instr, want_entry(coll_max=100_000_000, size_max=100))


def test_refuses_two_closes():
    instr = [decrease_ix(J.LONG, counter=1), decrease_ix(J.LONG, counter=2)]
    with pytest.raises(AdapterError, match="exactly one close"):
        make()._vet(J.Tx(tx_bytes(WALLET, instr)), "close",
                    {"asset": "SOL", "side": J.LONG, "legs": {}, "slippage_bps": J.CLOSE_SLIPPAGE_BPS})


# ---- gap 2: the price limit, checked against an independent mark ------------

def test_refuses_long_increase_limit_above_band():
    data = increase_data(J.to_usd(10), 100_000_000, J.LONG, limit=MARK * 1.10)
    with pytest.raises(AdapterError, match="price limit"):
        vet_entry([increase_ix(data=data)])


def test_refuses_short_increase_limit_below_band():
    data = increase_data(J.to_usd(10), 100_000_000, J.SHORT, limit=MARK * 0.90)
    with pytest.raises(AdapterError, match="price limit"):
        vet_entry([increase_ix(side=J.SHORT, data=data)], want_entry(side=J.SHORT))


def test_refuses_close_long_limit_below_band():
    data = decrease_data(J.to_usd(10), J.LONG, limit=MARK * 0.80)
    with pytest.raises(AdapterError, match="price limit"):
        make()._vet(J.Tx(tx_bytes(WALLET, [decrease_ix(J.LONG, data=data)])), "close",
                    {"asset": "SOL", "side": J.LONG, "legs": {}, "slippage_bps": J.CLOSE_SLIPPAGE_BPS})


def test_refuses_trigger_limit_outside_band():
    # a long-position stop at 40 is a sell; a fill limit of 20 is far below the band
    bad = trigger_ix("sl", J.LONG, data=trigger_data(J.to_usd(40.0), False, slip=20.0))
    with pytest.raises(AdapterError, match="price limit"):
        vet_entry([increase_ix(), bad])


def test_refuses_when_mark_unavailable(monkeypatch):
    def boom(_sym):
        raise ValueError("feed down")
    monkeypatch.setattr(J.provider, "mark", boom)
    with pytest.raises(AdapterError, match="independent"):
        vet_entry([increase_ix()])


# ---- __init__ and plain helpers -------------------------------------------

def test_rejects_key_that_does_not_match_wallet():
    with pytest.raises(AdapterError, match="does not match the wallet"):
        make({"api_key": STRANGER, "secret": KEY_TEXT})


def test_rejects_missing_key():
    with pytest.raises(AdapterError, match="trading wallet's secret key"):
        make({"api_key": WALLET, "secret": ""})


def test_position_carries_resting_trigger_legs_from_the_same_read(monkeypatch):
    """Jupiter's tpslRequests ride inside the position row position() already reads, so they ride along
    on position()["orders"] with no extra venue call. An entire-position leg's size is the position's."""
    a = make()
    monkeypatch.setattr(a, "_find", lambda sym: {
        "side": "long", "sizeTokenAmount": "2.5", "entryPriceUsd": "58.0",
        "liquidationPriceUsd": "40.0", "pnlAfterFeesUsd": "1.2",
        "tpslRequests": [
            {"requestType": "sl", "triggerPrice": "50.0", "positionRequestPubkey": "sl1", "entirePosition": True},
            {"requestType": "tp", "triggerPrice": "70.0", "positionRequestPubkey": "tp1", "entirePosition": True},
        ]})
    orders = a.position("SOLUSDT")["orders"]
    assert [o["kind"] for o in orders] == ["stop", "take_profit"]
    assert orders[0]["trigger"] == 50.0 and orders[0]["order_id"] == "sl1" and orders[0]["qty"] == pytest.approx(2.5)
    assert orders[1]["trigger"] == 70.0 and orders[1]["order_id"] == "tp1"


def test_malformed_trigger_legs_never_change_the_position(monkeypatch):
    """The trigger legs are display only. A bad leg must leave the money fields alone and never raise.
    No tpslRequests key -> "orders" absent (we do not know). An empty list -> "orders" == [] (the venue
    lists none). A non-dict leg makes the list unknown; a NaN/not-a-number trigger becomes None; the leg is kept."""
    a = make()
    row = {"side": "long", "sizeTokenAmount": "2.5", "entryPriceUsd": "58.0",
           "liquidationPriceUsd": "40.0", "pnlAfterFeesUsd": "1.2"}

    monkeypatch.setattr(a, "_find", lambda sym: dict(row))           # no tpslRequests key
    good = a.position("SOLUSDT")
    assert "orders" not in good

    monkeypatch.setattr(a, "_find", lambda sym: {**row, "tpslRequests": []})   # key present, empty
    empty = a.position("SOLUSDT")
    assert empty["orders"] == []                                     # venue lists none, honestly
    for f in ("side", "qty", "entry", "liquidation", "unrealized_pnl"):
        assert empty[f] == good[f]

    monkeypatch.setattr(a, "_find", lambda sym: {**row, "tpslRequests": [
        {"requestType": "sl", "triggerPrice": "oops", "positionRequestPubkey": "sl1", "entirePosition": True},
        {"requestType": "tp", "triggerPrice": float("inf"), "positionRequestPubkey": "tp1"},
    ]})
    pos = a.position("SOLUSDT")
    for f in ("side", "qty", "entry", "liquidation", "unrealized_pnl"):
        assert pos[f] == good[f]
    assert [o["kind"] for o in pos["orders"]] == ["stop", "take_profit"]
    assert pos["orders"][0]["trigger"] is None and pos["orders"][1]["trigger"] is None

    monkeypatch.setattr(a, "_find", lambda sym: {**row, "tpslRequests": ["not-a-dict"]})
    pos = a.position("SOLUSDT")
    assert "orders" not in pos and pos["side"] == good["side"]


def test_symbol_and_units():
    assert J.market_symbol("SOLUSDT") == "SOL"
    assert J.market_symbol("btcusdc") == "BTC"
    assert J.to_usd(58.123456) == 58_123_456
    assert J.from_usd(58_123_456) == pytest.approx(58.123456)


def test_round_qty():
    a = make()
    assert a.round_qty("SOL", 1.2345678901) == pytest.approx(1.23456789)   # 9 dp for SOL
    assert a.round_qty("BTC", 0.123456789) == pytest.approx(0.12345678)    # 8 dp for BTC
    assert a.round_qty("SOL", 0.0) == 0.0


# ---- versioned (v0) message + address-lookup-table resolution --------------

def test_v0_lookup_table_resolution():
    # A v0 message: two static keys (wallet signer+writable, a program), one lookup table that
    # supplies one writable and one readonly account. resolve() must rebuild the full list and
    # flag each account the way Solana does.
    table = "T" + "a" * 43                       # stand-in table address (value is never decoded here)
    extra_w, extra_r = px.b58encode(b"\x11" * 32), px.b58encode(b"\x22" * 32)
    prog = px.b58encode(b"\x33" * 32)
    body = bytearray()
    body.append(0x80)                            # version 0
    body += bytes([1, 0, 1])                     # 1 signer, 0 readonly-signed, 1 readonly-unsigned
    body += px.compact_u16(2) + px.b58decode(WALLET) + px.b58decode(prog)
    body += b"\x09" * 32                         # blockhash
    body += px.compact_u16(1) + bytes([1]) + px.compact_u16(2) + bytes([2, 3]) + px.compact_u16(0)
    body += px.compact_u16(1)                    # one lookup
    body += px.b58decode(table) if False else b"\x44" * 32   # table account key (32 bytes)
    body += px.compact_u16(1) + bytes([0]) + px.compact_u16(1) + bytes([1])   # writable[0], readonly[1]
    raw = px.compact_u16(1) + b"\x00" * 64 + bytes(body)
    tx = J.Tx(raw)
    assert tx.versioned and tx.num_required_sigs == 1
    keys, signer, writable = tx.resolve(lambda _addr: [extra_w, extra_r])
    assert keys == [WALLET, prog, extra_w, extra_r]
    assert signer == [True, False, False, False]
    assert writable == [True, False, True, False]


def test_refuses_writable_oracle_account():
    """The doves and pythnet price accounts are only read: a transaction marking either
    writable is refused, as the check's name says."""
    for idx in (8, 9):
        bad = trigger_ix("sl", J.LONG)
        k = list(bad["keys"])
        k[idx] = key(STRANGER, False, True)
        bad["keys"] = k
        with pytest.raises(AdapterError, match="writable"):
            vet_entry([increase_ix(), bad])


def test_refuses_writable_referral_account():
    def make_referral_writable(keys):
        keys[10] = key(STRANGER, False, True)
    with pytest.raises(AdapterError, match="writable"):
        make()._vet(J.Tx(tx_bytes(WALLET, [cu_price(), decrease_ix(J.LONG, tamper=make_referral_writable)])), "close",
                    {"asset": "SOL", "side": J.LONG, "legs": {}, "slippage_bps": J.CLOSE_SLIPPAGE_BPS})
