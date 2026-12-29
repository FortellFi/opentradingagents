"""Phoenix (https://phoenix.trade) perps, traded from your own Phoenix account on Solana.

This is not the Fortell adapter. Fortell runs its own accounts on Phoenix through its API;
here every order is a Solana transaction on YOUR Phoenix trader account.

Keys. A Phoenix trader account has two signers (docs: phoenix/collateral-and-accounts/accounts):
the wallet ``authority``, which can deposit and WITHDRAW, and a ``position_authority``, which
can only place and cancel orders and manage stops. This adapter takes the second one and
refuses the first, so a key stolen from this computer cannot move collateral out.
One-time setup, done outside this app: from your main wallet, set the account's position
authority to a fresh wallet (the ``DelegateTrader`` instruction, docs: sdk/accounts
#set-position-authority) and send that fresh wallet a little SOL for network fees. Then
connect with Wallet address = your main wallet's public address and Trading key = the fresh
wallet's secret key. What is left: the trading key can still place bad trades.

How an order travels. Phoenix's API builds the instructions (``POST /v1/ix/...``). The adapter
decodes every one and checks it does exactly what was asked (``vet`` and ``check_args``: the
programs, the market, your own trader accounts, the trading key as the only signer, side, size,
price limit, reduce-only, stop and target prices; the market and Phoenix's perp asset map are
confirmed on Solana through the connection's RPC; a new position may only go into an empty
isolated subaccount), puts them in a Solana transaction, signs it
here and sends it to a Solana RPC, which simulates it before it is accepted. Anything else is
refused unsigned. Phoenix has no relay for trades.

Margin. The API builds market orders for ISOLATED positions only (one subaccount per position,
funded from your cross account), so every position opened here is isolated.

Signing is ed25519, which the standard library lacks. ``cryptography`` (OpenSSL: audited and
constant-time) is installed on first use into the same private folder as CCXT, rather than a
hand-written curve that would sign money moves.

Symbols: ``BTCUSDT`` and ``BTCUSDC`` mean Phoenix's ``BTC``; ``AAPL`` and ``EURUSD`` are names of
their own (see ``providers.phoenix.market``).
"""
import base64
import json
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from datetime import datetime, timezone
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from dashboard.adapters import AdapterError, BaseAdapter, NoFillError, ProtectionError, UnknownOrderError, clean_orders
from dashboard.providers.phoenix import market as phoenix_symbol

API = "https://perp-api.phoenix.trade"
DEFAULT_RPC = "https://api.mainnet-beta.solana.com"
QUOTE_LOTS_PER_USD = Decimal(1_000_000)        # USDC has 6 decimals
MAX_TX_BYTES = 1232                            # Solana's packet limit for one transaction
MIN_FEE_SOL = 0.01                             # fees plus rent for the first stop-loss account
CLOSE_SLIPPAGE_PCT = 5.0                       # getting out matters more than the price
MARGIN_HEADROOM = Decimal("1.10")              # moved into the isolated account; the rest returns
CONFIRM_POLLS = 150                            # 1 s apart: a blockhash lives about 60-90 s
STATE_POLLS = 10
KINDS = {"crypto": "perp", "equities": "stock", "commodities": "commodity", "fx": "fx"}


class Refused(AdapterError):
    """Solana or Phoenix refused the transaction: it did not execute."""


# ---------------------------------------------------------------------- base58

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58encode(raw: bytes) -> str:
    n = int.from_bytes(raw, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = _B58[r] + out
    return "1" * (len(raw) - len(raw.lstrip(b"\0"))) + out


def b58decode(text: str) -> bytes:
    n = 0
    for c in text:
        i = _B58.find(c)
        if i < 0:
            raise ValueError("not base58")
        n = n * 58 + i
    body = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    return b"\0" * (len(text) - len(text.lstrip("1"))) + body


def address(text: str) -> str:
    """A Solana public address, checked: 32 bytes of base58."""
    try:
        ok = len(b58decode(text)) == 32
    except ValueError:
        ok = False
    if not ok:
        raise AdapterError("the wallet address is not a Solana address")
    return text


def short(addr: str) -> str:
    return f"{addr[:4]}…{addr[-4:]}"


# ---------------------------------------------------------------------- the trading key

def parse_key(text: str) -> Tuple[bytes, Optional[bytes]]:
    """(seed, public key) from what wallets export: base58 text, or the Solana CLI's list of
    64 numbers. Errors never quote the text, which is the secret itself."""
    bad = AdapterError("the trading key must be a Solana secret key: base58 text, or a list "
                       "of 64 numbers like the Solana CLI writes")
    text = (text or "").strip()
    try:
        raw = bytes(json.loads(text)) if text.startswith("[") else b58decode(text)
    except Exception:  # noqa: BLE001 - any parse error says the same, without the text
        raise bad from None
    if len(raw) == 64:
        return raw[:32], raw[32:]
    if len(raw) == 32:
        return raw, None
    raise bad


def lib_dir():
    from .ccxt_connector import lib_dir as ccxt_lib
    return ccxt_lib()


def _ed25519():
    """cryptography's Ed25519 key class, installed into the private lib folder on first use."""
    import importlib
    p = str(lib_dir())
    if p not in sys.path:
        sys.path.insert(0, p)
    sys.path_importer_cache.pop(p, None)
    importlib.invalidate_caches()
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    except ImportError:
        lib_dir().mkdir(parents=True, exist_ok=True)
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                            "--target", p, "cryptography"], capture_output=True, text=True)
        if r.returncode != 0:
            raise AdapterError("could not install the signing library (cryptography): "
                               + (r.stderr.strip().splitlines() or ["unknown error"])[-1]) from None
        importlib.invalidate_caches()
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return Ed25519PrivateKey


class Signer:
    """Holds the trading key and signs with it. Nothing else in the adapter sees the key."""

    def __init__(self, seed: bytes, public: Optional[bytes] = None):
        key_cls = _ed25519()
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        self._key = key_cls.from_private_bytes(seed)
        self.public = self._key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        if public is not None and public != self.public:
            raise AdapterError("the trading key is damaged: its two halves do not match")

    def sign(self, message: bytes) -> bytes:
        return self._key.sign(message)

    def __repr__(self):
        return f"<Signer {short(b58encode(self.public))}>"


# ---------------------------------------------------------------------- transactions

def compact_u16(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def compile_message(payer: str, instructions: List[Dict], blockhash: str) -> bytes:
    """A legacy Solana message. Accounts go signers-writable, signers-read-only,
    writable, read-only, with the fee payer first; that order is what the header counts."""
    metas: "OrderedDict[str, List[bool]]" = OrderedDict([(payer, [True, True])])
    for ix in instructions:
        for k in ix["keys"]:
            m = metas.setdefault(k["pubkey"], [False, False])
            m[0] = m[0] or bool(k.get("isSigner"))
            m[1] = m[1] or bool(k.get("isWritable"))
        metas.setdefault(ix["programId"], [False, False])
    keys = sorted(metas, key=lambda a: (not metas[a][0], not metas[a][1]))   # stable: payer stays first
    index = {a: i for i, a in enumerate(keys)}
    signed = [a for a in keys if metas[a][0]]
    header = bytes([len(signed), sum(1 for a in signed if not metas[a][1]),
                    sum(1 for a in keys if not metas[a][0] and not metas[a][1])])
    out = bytearray(header) + compact_u16(len(keys))
    for a in keys:
        out += b58decode(a).rjust(32, b"\0")
    out += b58decode(blockhash).rjust(32, b"\0")
    out += compact_u16(len(instructions))
    for ix in instructions:
        data = bytes(ix.get("data") or [])
        out.append(index[ix["programId"]])
        out += compact_u16(len(ix["keys"])) + bytes(index[k["pubkey"]] for k in ix["keys"])
        out += compact_u16(len(data)) + data
    return bytes(out)


# ---------------------------------------------------------------------- what may be signed
#
# The trading key signs what Phoenix's API builds, so a compromised or buggy API must not be
# able to slip in anything else, such as a System or Token transfer out of the trading wallet.
# Each transaction is checked before it is signed: the programs it calls, which Phoenix
# instructions those are, how many there are, and the priority fee it would pay.

#: Phoenix Eternal, mainnet. Source: Rise SDK, rust/ix/src/constants.rs (PROD_PHOENIX_PROGRAM_ID)
#: and ts/src/core/constants.ts, github.com/Ellipsis-Labs/rise-public.
PHOENIX_PROGRAM = "EtrnLzgbS7nMMy5fbD42kXiUzGg8XQzJ972Xtk1cjWih"
#: Solana's compute-budget program: sets the compute limit and the priority fee, nothing else.
COMPUTE_BUDGET = "ComputeBudget111111111111111111111111111111"
#: Not System, Token or Associated Token: Phoenix creates its own accounts from inside its
#: program, so a builder never needs them at the top level, and they are how money would leave.

MAX_CU_LIMIT = 1_400_000           # Solana's own maximum
MAX_CU_PRICE = 1_000_000           # micro-lamports per unit: at most 0.0014 SOL of priority fee

#: Phoenix instructions each action may contain (Rise SDK, rust/ix/src/discriminants.rs), and the
#: one it must. Isolated orders fund a child account from the cross one and sweep it back,
#: which is what the extra instructions are; a real mainnet isolated order carries exactly
#: realloc, sync, transfer, place_market_order and the two sweeps back.
_ORDER = {"realloc_trader", "register_trader", "sync_parent_to_child", "transfer_collateral",
          "place_market_order", "transfer_collateral_child_to_parent",
          "transfer_native_sol_from_child_to_parent",
          "create_conditional_orders_account", "place_stop_loss", "place_position_conditional_order"}
# transfer_spot_from_child_to_parent is not allowed: this adapter never moves spot collateral
# into a child account, so no order of its needs one back, and refusing it is one less to check.
_STOP = {"realloc_trader", "create_conditional_orders_account", "place_stop_loss",
         "place_position_conditional_order"}
ACTIONS = {  # action: (allowed, required one of, most instructions incl. compute budget)
    "entry": (_ORDER, {"place_market_order"}, 14),
    "close": (_ORDER, {"place_market_order"}, 14),
    "stop-loss": (_STOP, {"place_stop_loss", "place_position_conditional_order"}, 6),
    "cancel": ({"cancel_stop_loss", "cancel_conditional_order"},
               {"cancel_stop_loss", "cancel_conditional_order"}, 4),
}


def discriminator(name: str) -> bytes:
    """A Phoenix instruction's first 8 data bytes: sha256("global:<name>")[:8] (the Rise SDK's
    ``sha2_const``). Checked against a real mainnet isolated-order transaction."""
    import hashlib
    return hashlib.sha256(f"global:{name}".encode()).digest()[:8]


#: Never allowed; listed only so a refusal can name what it saw.
_NEVER = {"withdraw_funds", "withdraw_funds_with_fee", "withdraw_native_sol", "withdraw_spot",
          "withdraw_spot_with_fee", "withdraw_to_target_leverage", "deposit_funds", "delegate_trader",
          "transfer_native_sol", "transfer_spot", "create_escrow_request", "upsert_escrow_request",
          "close_trader_account", "place_market_order_delegated", "transfer_spot_from_child_to_parent"}
_NAMES = {discriminator(n): n for n in _NEVER.union(*(a | r for a, r, _ in ACTIONS.values()))}


def vet(instructions: List[Dict], action: str) -> None:
    """Refuse, before anything is signed, a transaction that does more than ``action`` needs."""
    allowed, required, most = ACTIONS[action]
    if len(instructions) > most:
        raise AdapterError(f"refused to sign the {action}: Phoenix built {len(instructions)} "
                           f"instructions, more than the {most} it ever needs")
    seen = set()
    for ix in instructions:
        prog, data = ix.get("programId"), bytes(ix.get("data") or [])
        if prog == COMPUTE_BUDGET:
            if data[:1] == b"\x02" and len(data) == 5 and int.from_bytes(data[1:], "little") <= MAX_CU_LIMIT:
                continue
            if data[:1] == b"\x03" and len(data) == 9 and int.from_bytes(data[1:], "little") <= MAX_CU_PRICE:
                continue
            raise AdapterError(f"refused to sign the {action}: a compute-budget instruction asks "
                               f"for more than this adapter allows (priority fee or limit)")
        if prog != PHOENIX_PROGRAM:
            raise AdapterError(f"refused to sign the {action}: an instruction calls program "
                               f"{short(str(prog))}, which is not Phoenix. Nothing was sent")
        name = _NAMES.get(data[:8])
        if name is None or name not in allowed:
            raise AdapterError(f"refused to sign the {action}: it contains a Phoenix instruction "
                               f"({name or data[:8].hex()}) that {'an' if action[0] in 'aeiou' else 'a'} {action} "
                               f"never needs. Nothing was sent")
        seen.add(name)
    if not seen & required:
        raise AdapterError(f"refused to sign the {action}: it does not contain "
                           f"{' or '.join(sorted(required))}. Nothing was sent")


# ---------------------------------------------------------------------- what each instruction does
#
# vet() checks WHICH instructions a transaction holds; check_args() checks WHAT each one does.
# Every account and every argument must be this call's own: the market resolved for the symbol,
# the user's trader accounts (derived here from the wallet, never taken from the API), the
# trading key as the only signer, and the side, size and price limit this adapter computed.
# Anything else, including bytes left over, is refused before signing: never "best effort".
#
# Layouts: Phoenix's Rise SDK, github.com/Ellipsis-Labs/rise-public, rust/ix/src (market_order.rs,
# order_packet.rs, place_stop_loss.rs, cancel_stop_loss.rs, conditional_order.rs,
# transfer_collateral.rs, sync_parent_to_child.rs, register_trader.rs, native_sol.rs, types.rs)
# and rust/accounts/src/pda.rs. The tests decode the SDK's own byte fixtures (instructions.json).

#: Rise SDK rust/ix/src/constants.rs (PROD_PHOENIX_LOG_AUTHORITY, PROD_PHOENIX_GLOBAL_CONFIGURATION).
LOG_AUTHORITY = "GdxfTLSsdSY37G6fZoYtdGDSfgFnbT2EmRpuePZxWShS"
GLOBAL_CONFIG = "2zskx2iyCvb6Stg7RBZkt1f6MrF4dpYtMG3yMvKwqtUZ"
SYSTEM_PROGRAM = "11111111111111111111111111111111"
MAX_SUBACCOUNT = 100               # isolated subaccounts are 1-100 (register_trader.rs)
STOP_FILL_BAND_PCT = Decimal(10)   # Phoenix's default stop-loss slippage (docs: take-profit-stop-loss)
MAX_CONDITIONAL_CAPACITY = 64      # slots in a conditional-orders account; the SDK uses 8 or 32
REDUCE_ONLY = 128                  # OrderFlags::ReduceOnly
BID, ASK = 0, 1                    # Side
GREATER, LESS = 0, 1               # Direction (trigger when price is above / below)

_P = 2 ** 255 - 19
_D = -121665 * pow(121666, _P - 2, _P) % _P


def _on_curve(raw: bytes) -> bool:
    """Is ``raw`` an ed25519 point? A program address must not be (Solana's
    ``bytes_are_curve_point``: the y coordinate decompresses iff (y²-1)/(dy²+1) is a square)."""
    y = (int.from_bytes(raw, "little") & ((1 << 255) - 1)) % _P
    w = (y * y - 1) * pow(_D * y * y + 1, _P - 2, _P) % _P
    return w == 0 or pow(w, (_P - 1) // 2, _P) == 1


def create_program_address(seeds, program: str) -> Optional[str]:
    import hashlib
    h = hashlib.sha256(b"".join(seeds) + b58decode(program) + b"ProgramDerivedAddress").digest()
    return None if _on_curve(h) else b58encode(h)


@lru_cache(maxsize=4096)
def pda(seeds: Tuple[bytes, ...], program: str = PHOENIX_PROGRAM) -> str:
    """Solana's find_program_address: the first bump from 255 down that is off the curve."""
    for bump in range(255, -1, -1):
        found = create_program_address(list(seeds) + [bytes([bump])], program)
        if found:
            return found
    raise AdapterError("no program address for these seeds")   # never happens in practice


def trader_pda(authority: str, sub: int, pda_index: int = 0) -> str:
    return pda((b"trader", b58decode(authority), bytes([pda_index, sub])))


def stop_loss_pda(trader_account: str, asset_id: int) -> str:
    return pda((b"stoploss", b58decode(trader_account), int(asset_id).to_bytes(8, "little")))


def conditional_orders_pda(trader_account: str) -> str:
    return pda((b"conditional_orders", b58decode(trader_account)))


def spline_pda(market: str) -> str:
    return pda((b"spline", b58decode(market)))


@lru_cache(maxsize=64)
def _children(authority: str) -> Dict[str, int]:
    """Isolated trader account -> its subaccount index, for this wallet."""
    return {trader_pda(authority, k): k for k in range(1, MAX_SUBACCOUNT + 1)}


class _Bad(Exception):
    """One instruction does not do what this call asked for."""


MAX_ARENAS = 64   # arena accounts checked per kind; Phoenix's metadata lists a handful


@lru_cache(maxsize=2)
def _arenas(kind: str) -> Dict[str, int]:
    """Phoenix's trader-index arena accounts (Rise SDK pda.rs): index -> address."""
    seed = b"global_trader_index" if kind == "index" else b"active_trader_buffer"
    return {pda((seed, i.to_bytes(2, "little"))): i for i in range(MAX_ARENAS)}


def _arena_run(keys: List[str], kinds: str) -> None:
    """``keys`` must be global trader index accounts, then (``kinds`` == "both") active trader
    buffer accounts: at least one of each, none repeated, nothing else."""
    index, buffer = _arenas("index"), _arenas("buffer")
    n = 0
    while n < len(keys) and keys[n] in index:
        n += 1
    rest = keys[n:]
    ok = n >= 1 and (not rest if kinds == "index" else rest and all(k in buffer for k in rest))
    if not ok or len(set(keys)) != len(keys):
        odd = next((k for k in keys if k not in index and k not in buffer), None)
        raise _Bad(f"names {short(odd)} among Phoenix's trader-index accounts, where it does not belong"
                   if odd else "lists Phoenix's trader-index accounts out of their layout")


class _Bytes:
    """Borsh, read strictly: past the 8-byte discriminator, every byte must be accounted for."""

    def __init__(self, data: bytes):
        self.d, self.i = data, 8

    def take(self, n: int) -> bytes:
        if self.i + n > len(self.d):
            raise _Bad("has fewer data bytes than its layout")
        out, self.i = self.d[self.i:self.i + n], self.i + n
        return out

    def u8(self) -> int:
        return self.take(1)[0]

    def u32(self) -> int:
        return int.from_bytes(self.take(4), "little")

    def u64(self) -> int:
        return int.from_bytes(self.take(8), "little")

    def flag(self) -> bool:
        v = self.u8()
        if v > 1:
            raise _Bad("has a malformed true/false or optional field")
        return bool(v)

    def opt(self, read):
        return read() if self.flag() else None

    def done(self):
        if self.i != len(self.d):
            raise _Bad(f"carries {len(self.d) - self.i} data bytes more than its layout")


def _ioc(r: _Bytes) -> Dict:
    if r.u8() != 2:
        raise _Bad("is not an immediate-or-cancel order")
    return {"side": r.u8(), "price": r.opt(r.u64), "lots": r.u64(), "quote_lots": r.opt(r.u64),
            "min_base_lots": r.u64(), "min_quote_lots": r.u64(), "self_trade": r.u8(),
            "match_limit": r.opt(r.u64), "client_order_id": r.take(16), "last_valid_slot": r.opt(r.u64),
            "flags": r.u8(), "cancel_existing": r.flag()}


def _trigger(r: _Bytes) -> Dict:
    return {"direction": r.u8(), "side": r.u8(), "kind": r.u8(), "trigger": r.u64(), "execution": r.u64()}


#: The arguments of every instruction this adapter may sign, in Borsh order (Rise SDK).
_LAYOUTS = {
    "realloc_trader": lambda r: {},
    "register_trader": lambda r: {"max_positions": r.u32(), "preferences": r.u32(), "pda_index": r.u8(),
                                  "subaccount": r.u8()},
    "sync_parent_to_child": lambda r: {},
    "transfer_collateral": lambda r: {"amount": r.u64()},
    "transfer_collateral_child_to_parent": lambda r: {},
    "transfer_native_sol_from_child_to_parent": lambda r: {},
    "place_market_order": _ioc,
    "place_stop_loss": lambda r: {"trigger": r.u64(), "execution": r.u64(), "size": r.u64(), "side": r.u8(),
                                  "direction": r.u8(), "kind": r.u8()},
    "place_position_conditional_order": lambda r: {
        "asset": r.u32(), "greater": r.opt(lambda: _trigger(r)), "less": r.opt(lambda: _trigger(r)),
        "lots": r.opt(r.u64), "percent": r.opt(r.u8)},
    "create_conditional_orders_account": lambda r: {"capacity": r.u8()},
    "cancel_stop_loss": lambda r: {"direction": r.u8()},
    "cancel_conditional_order": lambda r: {"index": r.u8(), "first": r.flag(), "second": r.flag()},
}


def decode(data: bytes) -> Tuple[str, Dict]:
    """(name, arguments) of a Phoenix instruction this adapter may sign; _Bad for anything
    else, for data shorter than the layout and for bytes left over."""
    name = _NAMES.get(bytes(data[:8]))
    if name not in _LAYOUTS:
        raise _Bad(f"({name or bytes(data[:8]).hex()}) has no layout this adapter checks")
    r = _Bytes(bytes(data))
    out = _LAYOUTS[name](r)
    r.done()
    return name, out


def account_discriminator(name: str) -> bytes:
    """A Phoenix account's first 8 bytes: sha256("account:<name>")[:8] (Rise SDK
    rust/accounts/src/discriminants.rs, ``sha2_const``)."""
    import hashlib
    return hashlib.sha256(f"account:{name}".encode()).digest()[:8]


#: GlobalConfigPrefixRaw (Rise SDK rust/accounts/src/global_config.rs, repr(C)): discriminant 8,
#: account key 32, authorities 256, mint 32, vault 32, then the perp asset map key at 360.
GLOBAL_CONFIG_PERP_MAP = slice(360, 392)
#: OrderbookHeader (rust/accounts/src/orderbook/header.rs, repr(C)): discriminant 0-8, status 8,
#: base lots decimals 9 (i8), padding, sequence number 16-32, asset id 32-36 (u32), padding,
#: asset symbol 40-56 (ASCII, NUL-padded).
ORDERBOOK_HEADER_LEN = 56


def market_keys(m: Dict, symbol: str) -> Tuple[str, str, int]:
    """(orderbook account, spline account, asset id) of a market, checked for consistency."""
    try:
        market = address(str(m["marketPubkey"]))
        spline = address(str(m["splinePubkey"]))
        asset = int(m["assetId"])
    except (KeyError, TypeError, ValueError, AdapterError):
        raise AdapterError(f"Phoenix did not say which accounts are the {symbol} market, so "
                           f"its orders cannot be checked; nothing was signed") from None
    if spline != spline_pda(market):
        raise AdapterError(f"Phoenix's {symbol} market details do not agree with each other "
                           f"(spline account); nothing was signed")
    return market, spline, asset


class _Check:
    """Checks one transaction's Phoenix instructions against ``want``, what this call asked for:

    ``market``: the market dict; ``sub``: the trader subaccount index, or None for "any isolated
    one, the same in every instruction" (a new entry); ``side``/``lots``/``ticks``/
    ``reduce_only``: the market order; ``transfer``: most quote lots the entry may fund the
    child with; ``long``: the position's side; ``sl``/``tp``: stop and target prices that may
    be placed; ``position_lots``: the size a stop leg may name; ``cancel_direction`` or
    ``cancel_index``: the one leg a cancel removes; ``perp_map``: Phoenix's perp asset map as
    Solana names it; ``busy``/``existing``: for an entry, the subaccounts trader state shows in
    use / registered (a missing ``busy`` refuses every subaccount)."""

    def __init__(self, want: Dict, authority: str, signer: str, symbol: str):
        self.w, self.authority, self.signer, self.symbol = want, authority, signer, symbol
        self.market, self.spline, self.asset = market_keys(want["market"], symbol)
        self.parent = trader_pda(authority, 0)
        self.sub: Optional[int] = want.get("sub")
        self.counts: Dict[str, int] = {}
        self.legs: set = set()
        self.transferred = 0

    # ------------------------------------------------ accounts
    def slots(self, ix: Dict, front: int, back: int = 0, arenas: Optional[str] = None,
              signers=(), maybe=()) -> List[str]:
        """The instruction's accounts, laid out exactly as the SDK does: ``front`` fixed accounts,
        then (``arenas``) Phoenix's trader-index arenas, then ``back`` fixed accounts. The only
        part whose length varies is the arena run, and every key in it must be one of Phoenix's
        derived arena accounts, so no account the layout does not name can slip in."""
        keys = ix.get("keys") or []
        if arenas is None and len(keys) != front + back:
            raise _Bad(f"has {len(keys)} accounts, not the {front + back} its layout has")
        if arenas is not None:
            if len(keys) < front + back + (1 if arenas == "index" else 2):
                raise _Bad(f"has {len(keys)} accounts, fewer than its layout has")
            _arena_run([str(k.get("pubkey")) for k in keys[front:len(keys) - back]], arenas)
        want_signer = {i % len(keys) for i in signers}
        out = []
        for i, k in enumerate(keys):
            key, signs = str(k.get("pubkey")), bool(k.get("isSigner"))
            if i in want_signer and not (signs and key == self.signer):
                raise _Bad(f"is not signed by the trading key in the place where it must be (account {i})")
            if signs and i not in want_signer and i not in maybe:
                raise _Bad(f"asks for a signature in a place that needs none (account {i})")
            if signs and key != self.signer:
                raise _Bad(f"asks {short(key)} to sign, which is not the trading key")
            out.append(key)
        for i, (key, what) in enumerate(((PHOENIX_PROGRAM, "Phoenix program"),
                                         (LOG_AUTHORITY, "Phoenix log authority"),
                                         (GLOBAL_CONFIG, "Phoenix configuration"))):
            if out[i] != key:
                raise _Bad(f"names {short(out[i])} where the {what} belongs")
        return out

    @staticmethod
    def is_(key: str, expect: str, what: str):
        if key != expect:
            raise _Bad(f"names {short(key)} as the {what}, not {short(expect)}")

    def perp_map(self, key: str):
        self.is_(key, self.w["perp_map"], "Phoenix perp asset map")

    def own_wallet(self, key: str):
        if key not in (self.authority, self.signer):
            raise _Bad(f"names {short(key)} as the trader wallet, which is not yours")

    def child(self, key: str) -> int:
        """The user's trader account this instruction acts on; the same one throughout."""
        if self.sub is not None:
            if key != trader_pda(self.authority, self.sub):
                raise _Bad(f"acts on trader account {short(key)}, not your subaccount {self.sub}")
            return self.sub
        k = _children(self.authority).get(key)
        if k is None:
            raise _Bad(f"acts on trader account {short(key)}, which is not one of your isolated subaccounts")
        if k in self.w.get("busy", range(MAX_SUBACCOUNT + 1)):   # unknown: every one is refused
            raise _Bad(f"puts the new position in your subaccount {k}, which already holds a position "
                       f"or open orders")
        self.sub = k
        return k

    # ------------------------------------------------ instructions (f: the decoded arguments)
    def realloc_trader(self, ix, f):
        k = self.slots(ix, 7, signers=(3,))
        self.own_wallet(k[4])
        self.child(k[5])
        self.is_(k[6], SYSTEM_PROGRAM, "system program")

    def register_trader(self, ix, f):
        k = self.slots(ix, 7, signers=(3,))
        self.is_(k[4], self.authority, "trader wallet")
        sub = self.child(k[5])
        self.is_(k[6], SYSTEM_PROGRAM, "system program")
        if (f["max_positions"], f["preferences"], f["pda_index"], f["subaccount"]) != (1, 0, 0, sub):
            raise _Bad("registers a subaccount with settings an isolated position never needs")
        if sub in self.w.get("existing", ()):
            raise _Bad(f"registers your subaccount {sub} again, which already exists")

    def sync_parent_to_child(self, ix, f):
        k = self.slots(ix, 6, arenas="index", signers=(3,))
        self.is_(k[4], self.parent, "parent trader account")
        self.child(k[5])

    def transfer_collateral(self, ix, f):
        k = self.slots(ix, 7, arenas="both", signers=(3,))     # no permission account: no delegation
        self.is_(k[4], self.parent, "account the collateral comes from")
        self.child(k[5])
        self.perp_map(k[6])
        most = int(self.w.get("transfer") or 0)
        self.transferred += f["amount"]
        if f["amount"] <= 0 or self.transferred > most:
            raise _Bad(f"moves {f['amount']} quote lots of collateral; this call asked for at most {most}")

    def transfer_collateral_child_to_parent(self, ix, f):
        k = self.slots(ix, 7, arenas="both", signers=(3,))
        self.child(k[4])
        self.is_(k[5], self.parent, "parent trader account")
        self.perp_map(k[6])

    def transfer_native_sol_from_child_to_parent(self, ix, f):
        k = self.slots(ix, 7, arenas="both", maybe=(3,))
        self.own_wallet(k[3])
        self.child(k[4])
        self.is_(k[5], self.parent, "parent trader account")
        self.perp_map(k[6])

    def place_market_order(self, ix, f):
        k = self.slots(ix, 6, 2, arenas="both", signers=(3,))
        self.child(k[4])
        self.perp_map(k[5])
        self.is_(k[-2], self.market, f"{self.symbol} market")
        self.is_(k[-1], self.spline, f"{self.symbol} spline")
        w = self.w
        if f["side"] != w["side"]:
            raise _Bad(f"{'buys' if f['side'] == BID else 'sells'}, the opposite of what this call asked for")
        if f["lots"] != w["lots"] or f["quote_lots"] is not None or f["min_base_lots"] > f["lots"]:
            raise _Bad(f"is for {f['lots']} lots, not the {w['lots']} asked for")
        if f["price"] != w["ticks"]:
            raise _Bad(f"has price limit {f['price']} ticks, not the {w['ticks']} computed (the slippage bound)")
        if f["flags"] != (REDUCE_ONLY if w.get("reduce_only") else 0):
            raise _Bad("is not reduce-only" if w.get("reduce_only") else
                       "is reduce-only or has unknown order flags")
        if f["self_trade"] > 2 or f["cancel_existing"]:
            raise _Bad("would cancel your other orders or has an unknown self-trade setting")

    def _leg(self, t: Dict, what: str):
        long, m = self.w["long"], self.w["market"]
        if t["side"] != (ASK if long else BID):
            raise _Bad(f"{what} would {'buy' if t['side'] == BID else 'sell'}, adding to the position "
                       f"instead of closing it")
        if t["kind"] not in (0, 1) or t["direction"] not in (GREATER, LESS):
            raise _Bad(f"{what} has an unknown order kind or trigger direction")
        which = "sl" if (t["direction"] == LESS) == long else "tp"
        name = "stop-loss" if which == "sl" else "take-profit"
        price = self.w.get(which)
        if price is None:
            raise _Bad(f"{what} places a {name} this call did not ask for")
        if which in self.legs:
            raise _Bad(f"{what} places a second {name}")
        trigger, execution = t["trigger"], t["execution"]
        if not to_ticks(price, m) <= trigger <= to_ticks(price, m, up=True):
            raise _Bad(f"{what} triggers at {from_ticks(trigger, m):g}, not the {name} of {price:g} asked for")
        at, band = _dec(from_ticks(trigger, m)), STOP_FILL_BAND_PCT / 100
        ok = (to_ticks(at * (1 - band), m) <= execution <= trigger) if t["side"] == ASK \
            else (trigger <= execution <= to_ticks(at * (1 + band), m, up=True))
        if not ok:
            raise _Bad(f"{what} would execute at {from_ticks(execution, m):g}, not within "
                       f"{STOP_FILL_BAND_PCT}% of its trigger on the side that fills")
        self.legs.add(which)

    def _protects(self, ix) -> List[str]:
        """The accounts shared by the two stop instructions: the user's own trader account and
        the resolved market, signed by the trading key as payer and as position authority."""
        k = self.slots(ix, 6, 5, arenas="both", signers=(3, -3))
        self.child(k[4])
        self.perp_map(k[5])
        self.is_(k[-5], self.market, f"{self.symbol} market")
        self.is_(k[-4], self.spline, f"{self.symbol} spline")
        self.is_(k[-1], SYSTEM_PROGRAM, "system program")
        return k

    def place_stop_loss(self, ix, f):
        k = self._protects(ix)
        self.is_(k[-2], stop_loss_pda(k[4], self.asset), "stop-loss account")
        if f["size"] not in (0, self.w.get("position_lots")):
            raise _Bad(f"covers {f['size']} lots, not the whole position")
        self._leg(f, "the stop instruction")

    def place_position_conditional_order(self, ix, f):
        k = self._protects(ix)
        self.is_(k[-2], conditional_orders_pda(k[4]), "conditional-orders account")
        if f["asset"] != self.asset:
            raise _Bad(f"is for asset {f['asset']}, not {self.symbol} ({self.asset})")
        lots, pct = f["lots"], f["percent"]
        if (lots is None) == (pct is None) or (pct is not None and pct != 100) \
                or (lots is not None and lots != self.w.get("position_lots")):
            raise _Bad("does not cover the whole position")
        if f["greater"] is None and f["less"] is None:
            raise _Bad("has no trigger")
        for leg, direction in ((f["greater"], GREATER), (f["less"], LESS)):
            if leg is not None:
                if leg["direction"] != direction:
                    raise _Bad("has a trigger filed under the wrong direction")
                self._leg(leg, "the conditional order")

    def create_conditional_orders_account(self, ix, f):
        k = self.slots(ix, 8, signers=(3,))
        self.own_wallet(k[4])
        self.child(k[5])
        self.is_(k[6], conditional_orders_pda(k[5]), "conditional-orders account")
        self.is_(k[7], SYSTEM_PROGRAM, "system program")
        if not 1 <= f["capacity"] <= MAX_CONDITIONAL_CAPACITY:
            raise _Bad(f"makes room for {f['capacity']} conditional orders, more than needed")

    def cancel_stop_loss(self, ix, f):
        k = self.slots(ix, 8, signers=(5,))
        self.own_wallet(k[3])                              # the funder, refunded the account's rent
        self.child(k[4])
        self.is_(k[6], stop_loss_pda(k[4], self.asset), f"{self.symbol} stop-loss account")
        self.is_(k[7], SYSTEM_PROGRAM, "system program")
        if f["direction"] != self.w.get("cancel_direction"):
            raise _Bad("cancels another leg than the one asked for")

    def cancel_conditional_order(self, ix, f):
        k = self.slots(ix, 7, signers=(4,))
        self.child(k[3])
        self.is_(k[5], self.market, f"{self.symbol} market")
        self.is_(k[6], conditional_orders_pda(k[3]), "conditional-orders account")
        if f["index"] != self.w.get("cancel_index"):
            raise _Bad(f"cancels conditional order {f['index']}, not {self.w.get('cancel_index')}")
        # which flag is which direction is not documented: only "one leg of this order" is checked
        if f["first"] == f["second"]:
            raise _Bad("cancels both legs or none, not the one leg asked for")

    #: at most this many of an instruction in one transaction (default 1)
    _MOST = {"place_stop_loss": 2, "place_position_conditional_order": 2}

    def run(self, ixs: List[Dict], action: str):
        for ix in ixs:
            if ix.get("programId") == COMPUTE_BUDGET:
                continue
            data = bytes(ix.get("data") or [])
            name = _NAMES[data[:8]]
            try:
                self.counts[name] = self.counts.get(name, 0) + 1
                if self.counts[name] > self._MOST.get(name, 1):
                    raise _Bad("appears more times than this action ever needs")
                getattr(self, name)(ix, decode(data)[1])
            except _Bad as e:
                raise AdapterError(f"refused to sign the {action}: its {name} instruction {e}. "
                                   f"Nothing was sent") from None
        if action == "stop-loss" and "sl" not in self.legs:
            raise AdapterError(f"refused to sign the {action}: it places no stop-loss. Nothing was sent")
        if action == "cancel" and sum(self.counts.values()) != 1:
            raise AdapterError(f"refused to sign the {action}: it does not cancel exactly one leg. "
                               f"Nothing was sent")

_ALLOWED = set().union(*(a for a, _, _ in ACTIONS.values()))
if not all(callable(getattr(_Check, n, None)) and n in _LAYOUTS for n in _ALLOWED):   # never allow what is not checked
    raise ImportError("phoenix: an allowed instruction has no argument check")


def check_args(ixs: List[Dict], action: str, want: Dict, authority: str, signer: str, symbol: str) -> None:
    """Refuse, before anything is signed, an instruction that does not do exactly what
    this call asked for (see ``_Check``). Run after ``vet``."""
    _Check(want, authority, signer, symbol).run(ixs, action)


# ---------------------------------------------------------------------- units

def _dec(v) -> Decimal:
    return Decimal(str(v))


def to_ticks(price: float, m: Dict, up: bool = False) -> int:
    """USD price -> Phoenix ticks, as the Rise SDK's priceUsdToTicks does."""
    tick, d = _dec(m["tickSize"]), int(m["baseLotsDecimals"])
    num = _dec(price) * QUOTE_LOTS_PER_USD
    den = tick * (Decimal(10) ** d if d >= 0 else 1)
    if d < 0:
        num *= Decimal(10) ** -d
    return int((num / den).to_integral_value(ROUND_CEILING if up else ROUND_FLOOR))


def from_ticks(ticks: int, m: Dict) -> float:
    tick, d = _dec(m["tickSize"]), int(m["baseLotsDecimals"])
    return float(_dec(ticks) * tick * (Decimal(10) ** d) / QUOTE_LOTS_PER_USD)


def to_lots(qty: float, m: Dict) -> int:
    """Base units -> whole base lots, rounded down."""
    return int((_dec(qty) * Decimal(10) ** int(m["baseLotsDecimals"])).to_integral_value(ROUND_FLOOR))


def from_lots(lots, m: Dict) -> float:
    return float(_dec(lots) / Decimal(10) ** int(m["baseLotsDecimals"]))


def _amt(v) -> Optional[float]:
    """Phoenix sends money as {"value","decimals","ui"} objects, or as plain strings."""
    if isinstance(v, dict):
        if v.get("ui") is not None:
            return float(v["ui"])
        if v.get("value") is not None:
            return float(v["value"]) / 10 ** int(v.get("decimals") or 0)
        return None
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def _ms(ts: str) -> Optional[int]:
    try:
        return int(datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
                   .replace(tzinfo=timezone.utc).timestamp() * 1000)
    except ValueError:
        return None


#: A stop-loss leg closes a long when price falls, a short when it rises; a take-profit the reverse.
def _direction(kind: str, close_side: str) -> str:
    falls = (kind == "sl") == (close_side == "ask")
    return "less_than" if falls else "greater_than"


_DONE = {"cancelled", "canceled", "triggered", "filled", "expired", "executed", "inactive"}
_TRIGGER_FIELDS = ("stopLossTriggers", "takeProfitTriggers", "conditionalStopLossTriggers",
                   "conditionalTakeProfitTriggers")


def _busy(sub: Dict) -> bool:
    """Does this subaccount hold a position, a live stop or target, or orders, in any market?
    A new isolated position must never land in one that does.

    LIMIT: this reads Phoenix's API (trader state), not Solana, so it catches a buggy builder but
    NOT a compromised API, which could report a used subaccount as empty. It is not read from
    the chain because the trader account's position map and its stop-loss and conditional-order
    accounts are not documented well enough here to decide "empty" with confidence."""
    rows = list(sub.get("positions") or []) + list(sub.get("triggers") or [])
    if any(float(r.get("basePositionLots") or 0) != 0 for r in sub.get("positions") or []):
        return True
    if any(str(t.get("status") or "active").lower() not in _DONE
           for r in rows for field in _TRIGGER_FIELDS for t in r.get(field) or []):
        return True
    return bool(sub.get("orders") or sub.get("openOrders") or sub.get("limitOrders"))


class Adapter(BaseAdapter):
    label = "Phoenix"
    #: orders fill against Phoenix's own book (the book check, ``orderbook.py``)
    BOOK_SOURCE = "phoenix"

    @classmethod
    def book_market(cls, symbol: str) -> str:
        return phoenix_symbol(symbol)

    def __init__(self, connection: Dict, secret: Dict[str, str]):
        super().__init__(connection, secret)
        self.authority = address((secret.get("api_key") or "").strip())
        if not (secret.get("secret") or "").strip():
            raise AdapterError("Phoenix needs the trading key: the secret key of the wallet you set "
                               "as this account's position authority")
        signer = Signer(*parse_key(secret["secret"]))
        self.trader = b58encode(signer.public)
        if self.trader == self.authority:
            raise AdapterError("that is your main wallet's key, which can withdraw. Make a separate "
                               "trading wallet, set it as this account's position authority, and use "
                               "its key here")
        self._signer = signer
        self.rpc_url = (secret.get("password") or DEFAULT_RPC).strip()
        if not self.rpc_url.startswith("https://"):
            raise AdapterError("the Solana RPC address must start with https://")
        self.secret = {"api_key": self.authority}   # the key lives in the signer, nowhere else
        self._markets: Dict[str, Tuple[float, Dict]] = {}
        self._perp_map: Optional[str] = None
        self._chain_markets: Dict[str, Tuple[str, int, int]] = {}   # market -> (symbol, asset id, lot decimals)
        self._sleep = time.sleep

    # ------------------------------------------------------------------ transport

    def _api(self, method: str, path: str, params: Optional[Dict] = None, body=None):
        url = API + path
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                     method=method, headers={"Content-Type": "application/json",
                                                             "User-Agent": "opentradingagents/0.1"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            detail = (e.read() or b"").decode(errors="replace")[:300]
            raise AdapterError(f"Phoenix {path} failed ({e.code}): {detail}") from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise AdapterError(f"Phoenix {path} failed: {getattr(e, 'reason', e)}") from None

    def _rpc(self, method: str, params: List):
        """One Solana JSON-RPC call. The RPC address may hold an API key: never in an error."""
        req = urllib.request.Request(self.rpc_url, method="POST", headers={
            "Content-Type": "application/json", "User-Agent": "opentradingagents/0.1"},
            data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode())
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                out = json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            raise AdapterError(f"Solana RPC {method} failed ({e.code})") from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            why = str(getattr(e, "reason", e)).replace(self.rpc_url, "<rpc>")
            raise AdapterError(f"Solana RPC {method} failed: {why}") from None
        err = out.get("error")
        if err:
            if method == "sendTransaction":
                raise Refused(_why(err))
            raise AdapterError(f"Solana RPC {method}: {(err or {}).get('message', err)}")
        return out.get("result")

    def _send(self, path: str, body: Dict, what: str, symbol: str, want: Dict) -> Tuple[str, bool]:
        """Build with Phoenix, check, sign here, send through the RPC. Returns (signature, landed).
        ``want`` is what this call asked for; every instruction is checked against it.

        ``landed`` False is certain: the transaction's blockhash expired without it, so it can
        never execute. When neither is known in time this raises instead of guessing."""
        ixs = self._api("POST", path, body=body)
        if not isinstance(ixs, list) or not ixs:
            raise AdapterError(f"Phoenix {path} built no instructions for this {what}")
        others = {k["pubkey"] for ix in ixs for k in ix.get("keys", []) if k.get("isSigner")} - {self.trader}
        if others:
            raise AdapterError(f"this {what} needs a signature from {', '.join(short(a) for a in sorted(others))}, "
                               f"not just the trading key, so it was not sent. Check that the trading "
                               f"wallet is this account's position authority")
        vet(ixs, what)
        self._market_on_chain(want["market"], symbol)
        want = {**want, "perp_map": self._perp_asset_map()}
        check_args(ixs, what, want, self.authority, self.trader, phoenix_symbol(symbol))
        bh = self._rpc("getLatestBlockhash", [{"commitment": "confirmed"}])["value"]
        msg = compile_message(self.trader, ixs, bh["blockhash"])
        sig = self._signer.sign(msg)
        tx = compact_u16(1) + sig + msg
        if len(tx) > MAX_TX_BYTES:
            raise AdapterError(f"the {what} transaction is {len(tx)} bytes, over Solana's {MAX_TX_BYTES}")
        txid = b58encode(sig)
        try:
            self._rpc("sendTransaction", [base64.b64encode(tx).decode(),
                                          {"encoding": "base64", "preflightCommitment": "confirmed"}])
        except Refused:
            raise
        except AdapterError:
            pass   # a lost reply is not a lost transaction: the RPC may have forwarded it
        return txid, self._confirm(txid, int(bh["lastValidBlockHeight"]))

    def _phoenix_account(self, addr: str, length: int, kind: str) -> bytes:
        """The first ``length`` bytes of a Phoenix-owned account of ``kind``, read from Solana
        through the connection's own RPC rather than from Phoenix's API."""
        res = self._rpc("getAccountInfo", [addr, {"encoding": "base64", "commitment": "confirmed",
                                                  "dataSlice": {"offset": 0, "length": length}}]) or {}
        v = res.get("value") or {}
        try:
            data = base64.b64decode((v.get("data") or [""])[0])
        except (ValueError, TypeError):
            data = b""
        if v.get("owner") != PHOENIX_PROGRAM or len(data) < length or data[:8] != account_discriminator(kind):
            raise AdapterError(f"Solana does not show {short(addr)} as a Phoenix {kind.replace('_', ' ')} "
                               f"account, so nothing was signed")
        return data

    def _perp_asset_map(self) -> str:
        """Phoenix's perp asset map, as its global configuration on Solana names it."""
        if self._perp_map is None:
            data = self._phoenix_account(GLOBAL_CONFIG, GLOBAL_CONFIG_PERP_MAP.stop, "global_configuration")
            self._perp_map = b58encode(data[GLOBAL_CONFIG_PERP_MAP])
        return self._perp_map

    def _market_on_chain(self, m: Dict, symbol: str) -> None:
        """The market account the API names must be, on Solana, Phoenix's orderbook for this
        symbol with the asset id and lot size the API gave: a compromised API cannot point an
        order at another market."""
        market, _, asset = market_keys(m, symbol)
        name = phoenix_symbol(symbol)
        on_chain = self._chain_markets.get(market)       # what Solana said: read once, compared every call
        if on_chain is None:
            data = self._phoenix_account(market, ORDERBOOK_HEADER_LEN, "orderbook")
            on_chain = (data[40:56].split(b"\0")[0].decode("ascii", "replace"),
                        int.from_bytes(data[32:36], "little"), int.from_bytes(data[9:10], "little", signed=True))
            self._chain_markets[market] = on_chain
        try:
            said = (name, asset, int(m.get("baseLotsDecimals")))
        except (TypeError, ValueError):
            said = None
        if on_chain != said or str(m.get("symbol", name)) != name:
            raise AdapterError(f"Phoenix's API and Solana disagree about the {name} market "
                               f"(symbol, asset id or lot size), so nothing was signed")

    def _confirm(self, txid: str, last_valid: int) -> bool:
        for _ in range(CONFIRM_POLLS):
            st = (self._rpc("getSignatureStatuses", [[txid]]) or {}).get("value", [None])[0]
            if st and st.get("err"):
                raise Refused(f"the transaction failed on chain: {st['err']}")
            if st and st.get("confirmationStatus") in ("confirmed", "finalized"):
                return True
            if st is None and int(self._rpc("getBlockHeight", [{"commitment": "confirmed"}]) or 0) > last_valid:
                return False
            self._sleep(1.0)
        # neither landed nor expired: unknown, never "not placed" (an entry is then tracked)
        raise UnknownOrderError(f"Solana did not confirm transaction {txid} in time, and it may still "
                                f"land. Check the position on phoenix.trade", order_id=txid)

    def _settle(self, symbol: str, want_open: bool) -> Optional[Dict]:
        """Phoenix's account view trails the chain by a moment: wait for it to catch up."""
        for i in range(STATE_POLLS):
            f = self._find(symbol)
            if (f is not None) == want_open:
                return f
            if i < STATE_POLLS - 1:
                self._sleep(1.0)
        return f

    # ------------------------------------------------------------------ reads

    def _market(self, symbol: str) -> Dict:
        name = phoenix_symbol(symbol)
        at, m = self._markets.get(name, (0.0, None))
        if m is None or time.time() - at > 60:
            m = self._api("GET", f"/v1/view/exchange/market/{urllib.parse.quote(name)}")
            if not isinstance(m, dict) or "tickSize" not in m or "baseLotsDecimals" not in m:
                raise AdapterError(f"{symbol} is not a Phoenix market ({name})")
            self._markets[name] = (time.time(), m)
        return m

    def _state(self) -> List[Dict]:
        res = self._api("GET", f"/v1/trader/state/{self.authority}", {"traderPdaIndex": 0}) or {}
        snap = res.get("snapshot") or {}
        if (snap.get("capabilities") or {}).get("state") == "uninitialized" or not snap.get("subaccounts"):
            raise AdapterError(f"no Phoenix trader account for wallet {short(self.authority)}. Open "
                               f"phoenix.trade with that wallet and deposit first")
        return snap["subaccounts"]

    def _find(self, symbol: str, subs: Optional[List[Dict]] = None) -> Optional[Dict]:
        """This symbol's open position: the isolated one first, since that is what we open."""
        name = phoenix_symbol(symbol)
        found = []
        for sub in subs if subs is not None else self._state():
            for row in sub.get("positions") or []:
                if row.get("symbol") == name and float(row.get("basePositionLots") or 0) != 0:
                    found.append((int(sub.get("subaccountIndex") or 0) == 0, sub, row))
        if not found:
            return None
        _, sub, row = sorted(found, key=lambda f: f[0])[0]
        return {"sub": int(sub.get("subaccountIndex") or 0), "subaccount": sub, "row": row}

    def _legs(self, symbol: str, sub: Dict) -> List[Dict]:
        """Live stop-loss and take-profit legs on this symbol in one subaccount."""
        name, legs = phoenix_symbol(symbol), []
        rows = [r for r in sub.get("positions") or [] if r.get("symbol") == name]
        rows += [r for r in sub.get("triggers") or [] if r.get("symbol") == name]
        for r in rows:
            for field, kind, cond in (("stopLossTriggers", "sl", False), ("takeProfitTriggers", "tp", False),
                                      ("conditionalStopLossTriggers", "sl", True),
                                      ("conditionalTakeProfitTriggers", "tp", True)):
                for t in r.get(field) or []:
                    if str(t.get("status") or "active").lower() in _DONE:
                        continue
                    trig = t.get("trigger") or {}
                    ident = t.get("stopLossId") or t.get("takeProfitId") or t.get("conditionalStopLossId") \
                        or t.get("conditionalTakeProfitId")
                    close_side = str(trig.get("side") or "").lower()
                    legs.append({"kind": kind, "conditional": cond, "id": ident,
                                 "trigger": _amt(trig.get("price")),
                                 "direction": _direction(kind, close_side) if close_side in ("bid", "ask")
                                 else None})
        return legs

    # ------------------------------------------------------------------ account

    def check(self) -> Dict:
        subs = self._state()
        lamports = (self._rpc("getBalance", [self.trader, {"commitment": "confirmed"}]) or {}).get("value") or 0
        if lamports / 1e9 < MIN_FEE_SOL:
            raise AdapterError(f"the trading wallet {short(self.trader)} needs at least {MIN_FEE_SOL} SOL "
                               f"to pay network fees; it has {lamports / 1e9:g}")
        return {"ok": True, "balance": self._equity(subs), "currency": "USDC",
                "account": f"wallet {short(self.authority)} · trading key {short(self.trader)}"}

    @staticmethod
    def _equity(subs: List[Dict]) -> float:
        total, seen = 0.0, False
        for sub in subs:
            v = _amt((sub.get("margin") or {}).get("portfolioValue"))
            if v is not None:
                total, seen = total + v, True
        if not seen:
            raise AdapterError("Phoenix could not value this account right now (margin unavailable)")
        return total

    def balance(self, symbol: str) -> float:
        return self._equity(self._state())

    def free_margin(self, symbol: str) -> float:
        """What the cross account can still move into a new isolated position."""
        cross = next((s for s in self._state() if int(s.get("subaccountIndex") or 0) == 0), {})
        mg = cross.get("margin") or {}
        free = _amt(mg.get("withdrawableQuoteCollateral"))
        if free is None:
            free = (_amt(mg.get("effectiveCollateral")) or 0.0) - (_amt(mg.get("initialMargin")) or 0.0)
        return max(free, 0.0)

    def market(self, symbol: str) -> Optional[Dict]:
        m = self._market(symbol)
        tiers = m.get("leverageTiers") or [{}]
        return {"base": m.get("symbol"), "quote": "USDC",
                "kind": KINDS.get(str((m.get("metadata") or {}).get("assetClass") or "").lower(), "perp"),
                "tick": from_ticks(1, m), "lot": from_lots(1, m),
                "max_leverage": tiers[0].get("maxLeverage")}

    def price(self, symbol: str) -> float:
        name = phoenix_symbol(symbol)
        res = self._api("GET", f"/v1/market/{urllib.parse.quote(name)}/mark-price") or {}
        px = _amt((res.get("markPrice") or {}).get("price"))
        if not px:
            raise AdapterError(f"Phoenix has no mark price for {name} right now")
        return px

    # ------------------------------------------------------------------ positions

    def position(self, symbol: str) -> Optional[Dict]:
        f = self._find(symbol)
        if f is None:
            return None
        m = self._market(symbol)
        lots = float(f["row"]["basePositionLots"])
        qty, entry = abs(from_lots(lots, m)), float(f["row"].get("entryPriceUsd") or 0.0)
        side = "long" if lots > 0 else "short"
        liq = _amt(((f["subaccount"].get("margin") or {}).get("positions") or {})
                   .get(phoenix_symbol(symbol), {}).get("liquidationPrice"))
        try:
            pnl = (self.price(symbol) - entry) * qty * (1 if side == "long" else -1)
        except AdapterError:
            pnl = 0.0
        out = {"side": side, "qty": qty, "entry": entry, "liquidation": liq if liq and liq > 0 else None,
               "unrealized_pnl": pnl}
        # resting trigger legs are already in the subaccount this read fetched (no extra venue call).
        # Display only: wrapped so a malformed subaccount can never make position() fail. We read the
        # position's own subaccount, so set "orders" (even empty) to say this is the venue's list; an
        # empty list then shows honestly as "No stop seen at the venue".
        try:
            legs = self._legs(symbol, f["subaccount"])
            cleaned = clean_orders([{"kind": "take_profit" if lg.get("kind") == "tp" else "stop",
                                     "trigger": lg.get("trigger"), "qty": None,
                                     "order_id": lg.get("id"), "status": "active"} for lg in legs])
            if cleaned is not None:
                out["orders"] = cleaned
        except Exception:
            out.pop("orders", None)
        return out

    def round_qty(self, symbol: str, qty: float) -> float:
        m = self._market(symbol)
        lots = to_lots(max(qty, 0.0), m)
        return from_lots(lots, m) if lots >= 1 else 0.0

    def _fills(self, symbol: str) -> List[Dict]:
        res = self._api("GET", f"/v1/trader/{self.authority}/trades-history",
                        {"pdaIndex": 0, "marketSymbol": phoenix_symbol(symbol), "limit": 100}) or {}
        return res.get("data") or []

    def exit_fills(self, symbol: str, side: str, since_ms: int) -> Optional[Dict]:
        """Fills that shrank a ``side`` position. ``baseLotsDelta`` is in base units here,
        whatever its name says (the trader-state rows are the ones counted in lots)."""
        qty = cost = fee = 0.0
        for r in self._fills(symbol):
            at, delta = _ms(r.get("timestamp")), _amt(r.get("baseLotsDelta")) or 0.0
            before = _amt(r.get("baseLotsBefore")) or 0.0
            if at is None or at < since_ms:
                continue
            closing = (before > 0 and delta < 0) if side == "long" else (before < 0 and delta > 0)
            if not closing:
                continue
            q = min(abs(delta), abs(before))
            qty += q
            cost += q * (_amt(r.get("price")) or 0.0)
            fee += _amt(r.get("fees")) or 0.0
        if qty <= 0:
            return None
        return {"price": cost / qty, "qty": qty, "fee": round(fee, 6)}

    # ------------------------------------------------------------------ orders

    def _who(self) -> Dict:
        return {"authority": self.authority, "positionAuthority": self.trader, "feePayer": self.trader}

    def open(self, symbol: str, side: str, qty: float, stop: float, target: Optional[float],
             leverage: float, margin_mode: str, max_slippage_pct: float = 0.2) -> Dict:
        m = self._market(symbol)
        if m.get("marketStatus", "active") != "active":
            raise AdapterError(f"{symbol} is not trading on Phoenix right now ({m.get('marketStatus')})")
        subs = self._state()        # raises if the account cannot be read: nothing is built then
        if self._find(symbol, subs) is not None:
            raise AdapterError(f"there is already a Phoenix position in {phoenix_symbol(symbol)}; "
                               f"close it first so this one is not added to it")
        existing = {int(sub.get("subaccountIndex") or 0) for sub in subs}
        busy = {int(sub.get("subaccountIndex") or 0) for sub in subs if _busy(sub)}
        lots = to_lots(qty, m)
        if lots < 1:
            raise NoFillError(f"{qty} is less than one Phoenix lot of {phoenix_symbol(symbol)}")
        long = side == "long"
        mark = self.price(symbol)
        worst = mark * (1 + max_slippage_pct / 100) if long else mark * (1 - max_slippage_pct / 100)
        max_lev = float(((m.get("leverageTiers") or [{}])[0]).get("maxLeverage") or 1)
        lev = max(1.0, min(float(leverage), max_lev))
        notional = _dec(from_lots(lots, m)) * _dec(worst)
        fees = notional * _dec(m.get("takerFee") or 0.001) * 2
        transfer = int(((notional / _dec(lev)) * MARGIN_HEADROOM + fees) * QUOTE_LOTS_PER_USD) + 1
        tpsl = {"stopLossTriggerPrice": stop}
        if target is not None:
            tpsl["takeProfitTriggerPrice"] = target
        body = {**self._who(), "symbol": phoenix_symbol(symbol), "side": "bid" if long else "ask",
                "numBaseLots": lots, "maxPriceInTicks": to_ticks(worst, m, up=not long),
                "transferAmount": transfer, "tpSl": tpsl}
        want = {"market": m, "sub": None, "side": BID if long else ASK, "lots": lots,
                "ticks": body["maxPriceInTicks"], "reduce_only": False, "transfer": transfer,
                "long": long, "sl": stop, "tp": target, "position_lots": lots,
                "busy": busy, "existing": existing}
        # no targetLeverage: it adds WithdrawToTargetLeverage, which vet() does not let through;
        # the 10% headroom comes back to the cross account when the position closes
        txid, landed, why = None, False, ""
        try:
            txid, landed = self._send("/v1/ix/place-isolated-market-order", body, "entry", symbol, want)
        except Refused as e:
            why = f": {e}"
        # The account is what counts, never the reply: a slow account view must not turn a
        # live position into "nothing filled".
        try:
            f = self._settle(symbol, want_open=True) if landed else self._find(symbol)
        except AdapterError as e:
            if not landed:
                raise
            raise UnknownOrderError(f"the entry landed (transaction {txid}) but the position could not be "
                                    f"read ({e}). It may be live: it was not sent again", order_id=txid) from e
        if f is None:
            if landed:
                # it executed on chain; an account view that does not show it yet is not "nothing
                # filled", which would send the order again. Unknown: the engine tracks it.
                filled = any(r.get("signature") == txid for r in self._fills(symbol))
                raise UnknownOrderError(
                    f"the entry {'filled' if filled else 'landed'} (transaction {txid}) but Phoenix does not "
                    f"show the position yet. It was not sent again; check it on phoenix.trade", order_id=txid)
            # refused on chain, or expired without landing: it can never execute
            raise NoFillError(f"nothing filled within {max_slippage_pct}% of {mark:g}{why}")
        pos = self.position(symbol)
        warnings = []
        if lev < float(leverage):
            warnings.append(f"leverage capped at {lev:g}x by Phoenix for {phoenix_symbol(symbol)}")
        if margin_mode != "isolated":
            warnings.append("Phoenix positions opened here are always isolated")
        if to_lots(pos["qty"], m) < lots:
            warnings.append(f"part fill: {pos['qty']:g} of {from_lots(lots, m):g}")
        legs = self._legs(symbol, f["subaccount"])
        if not any(leg["kind"] == "sl" for leg in legs):
            legs = self._place_stop(symbol, f, long, stop, {"qty": pos["qty"], "price": pos["entry"],
                                                              "order_id": txid})
        if target is not None and not any(leg["kind"] == "tp" for leg in legs):
            warnings.append("take-profit not placed on Phoenix; the stop-loss is")
        sl = next(leg for leg in legs if leg["kind"] == "sl")
        tp = next((leg for leg in legs if leg["kind"] == "tp"), None)
        return {"order_id": txid or "phoenix-entry", "price": pos["entry"], "qty": pos["qty"],
                "stop_order_id": sl["id"] or f"phoenix-sl-{f['sub']}",
                "target_order_id": (tp["id"] or f"phoenix-tp-{f['sub']}") if tp else None,
                "warnings": warnings}

    def _place_stop(self, symbol: str, f: Dict, long: bool, stop: float,
                    filled: Optional[Dict] = None) -> List[Dict]:
        """The entry carries its stop. If the stop is not on the account after all, place it
        alone; if that fails too, close the position: it must never stay open unprotected.
        ``filled`` (qty, price, order_id) is what the error carries if that close fails too."""
        err = None
        try:
            want = {"market": self._market(symbol), "sub": f["sub"], "long": long, "sl": stop,
                    "position_lots": int(abs(float(f["row"]["basePositionLots"])))}
            self._send("/v1/ix/place-stop-loss-order", {
                **self._who(), "symbol": phoenix_symbol(symbol), "side": "bid" if long else "ask",
                "traderPdaIndex": 0, "traderSubaccountIndex": f["sub"], "isIsolated": f["sub"] > 0,
                "stopLossTriggerPrice": stop}, "stop-loss", symbol, want)
        except AdapterError as e:
            err = e
        for i in range(1 if err else STATE_POLLS):
            now = self._find(symbol)
            legs = self._legs(symbol, now["subaccount"]) if now else []
            if any(leg["kind"] == "sl" for leg in legs):
                return legs
            if i < STATE_POLLS - 1 and not err:
                self._sleep(1.0)
        why = f" ({err})" if err else ""
        try:
            self.close(symbol)
        except Exception as e:  # noqa: BLE001 - never report a close that did not happen
            raise ProtectionError(f"Phoenix did not take the stop-loss{why}, and closing failed ({e}): "
                                  f"the position is OPEN WITHOUT A STOP. Close it on phoenix.trade",
                                  still_open=filled or {}) from None
        raise ProtectionError(f"Phoenix did not take the stop-loss{why}; the position was closed")

    def cleanup(self, symbol: str) -> int:
        """Cancel every stop-loss and take-profit leg on this symbol, in every subaccount.
        This adapter places no resting limit orders, and Phoenix's API has no builder to cancel
        them, so any you placed by hand on phoenix.trade stay."""
        n = 0
        for sub in self._state():
            idx = int(sub.get("subaccountIndex") or 0)
            where = {**self._who(), "symbol": phoenix_symbol(symbol), "traderPdaIndex": 0,
                     "traderSubaccountIndex": idx, "isIsolated": idx > 0}
            where.pop("feePayer")
            done = set()
            for leg in self._legs(symbol, sub):
                if leg["conditional"]:
                    try:
                        index = int(leg["id"])
                    except (TypeError, ValueError):
                        raise AdapterError(f"cannot cancel conditional order {leg['id']!r} on "
                                           f"{phoenix_symbol(symbol)}: no numeric index") from None
                    self._send("/v1/ix/cancel-conditional-order", {
                        **where, "executionDirection": leg["direction"] or "less_than",
                        "conditionalOrderIndex": index}, "cancel", symbol,
                        {"market": self._market(symbol), "sub": idx, "cancel_index": index})
                    n += 1
                    continue
                # one stop-loss leg per direction; a leg that does not say its side gets both
                for d in [leg["direction"]] if leg["direction"] else ["less_than", "greater_than"]:
                    if d in done:
                        continue
                    try:
                        self._send("/v1/ix/cancel-stop-loss-order", {**where, "executionDirection": d}, "cancel",
                                   symbol, {"market": self._market(symbol), "sub": idx,
                                            "cancel_direction": LESS if d == "less_than" else GREATER})
                    except Refused:
                        if leg["direction"]:
                            raise
                        continue   # the guessed side held nothing
                    done.add(d)
                    n += 1
        return n

    def close(self, symbol: str) -> Dict:
        f = self._find(symbol)
        if f is None:
            return {}   # one read: the engine confirms it gone before anything is cancelled
        m = self._market(symbol)
        lots = int(abs(float(f["row"]["basePositionLots"])))
        long = float(f["row"]["basePositionLots"]) > 0
        mark = self.price(symbol)
        worst = mark * (1 - CLOSE_SLIPPAGE_PCT / 100) if long else mark * (1 + CLOSE_SLIPPAGE_PCT / 100)
        body = {**self._who(), "symbol": phoenix_symbol(symbol), "side": "ask" if long else "bid",
                "numBaseLots": lots, "maxPriceInTicks": to_ticks(worst, m, up=long),
                "isReduceOnly": True}
        want = {"market": m, "sub": f["sub"], "side": ASK if long else BID, "lots": lots,
                "ticks": body["maxPriceInTicks"], "reduce_only": True, "long": long}
        txid, landed = self._send("/v1/ix/place-isolated-market-order", body, "close", symbol, want)
        if not landed:
            raise AdapterError(f"the close of {phoenix_symbol(symbol)} expired before it reached Solana; "
                               f"the position is still open")
        if self._settle(symbol, want_open=False) is not None:
            # leave the stop in place: the engine keeps tracking a position that is still open
            raise AdapterError(f"the close of {phoenix_symbol(symbol)} did not fully fill; it is still open")
        self.confirm_closed(symbol, lambda: self._find(symbol))
        self.cleanup(symbol)
        rows = [r for r in self._fills(symbol) if r.get("signature") == txid]
        q = sum(abs(_amt(r.get("baseLotsDelta")) or 0.0) for r in rows)
        price = sum(abs(_amt(r.get("baseLotsDelta")) or 0.0) * (_amt(r.get("price")) or 0.0) for r in rows) / q \
            if q else mark
        return {"order_id": txid, "price": price, "qty": from_lots(lots, m)}


def _why(err: Dict) -> str:
    """The useful part of a refused send: the message and the program's own last word."""
    msg = str((err or {}).get("message") or err)
    logs = ((err or {}).get("data") or {}).get("logs") or []
    last = next((ln for ln in reversed(logs) if "rror" in ln or "failed" in ln), None)
    return f"{msg} ({last})" if last else msg
