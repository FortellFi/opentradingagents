"""Jupiter Perps (https://jup.ag/perps), traded from a DEDICATED trading wallet on Solana.

What this is. Jupiter's perpetuals are oracle-priced perps against the JLP pool (SOL, ETH and
BTC). There is no trade-only key on Jupiter: whoever signs an order is the wallet that holds the
collateral and could also move it out. So this adapter does NOT use your main wallet. It uses a
DEDICATED TRADING WALLET -- a fresh Solana keypair that holds ONLY the money you are willing to
trade here. If that key is ever stolen, the most that is at risk is the balance you put on it.

Keys. The connection takes one wallet: the dedicated trading wallet's public address and its
secret key (base58, or the Solana CLI's list of 64 numbers), plus an optional Solana RPC address.
Set it up outside this app: make a fresh keypair (``solana-keygen new``), send it only the trading
money (USDC for shorts; the asset -- SOL, wETH or wBTC -- for longs) and a little SOL for fees.
The key here can place and close Jupiter perp positions and move the collateral those orders need;
it must never be your main wallet.

How an order travels (the phoenix.py model, stricter). Jupiter's own API
(``https://perps-api.jup.ag/v2``, the one the official ``jup`` CLI uses) builds an UNSIGNED Solana
transaction for the order. Because a stolen key here CAN move funds, this adapter trusts nothing
the API builds: it decodes the whole transaction (a versioned v0 message, address-lookup tables
resolved on-chain) and refuses to sign unless EVERY instruction is one it expects --
   * only the Jupiter Perpetuals program, the compute-budget program, the system and token
     programs, and the associated-token program may appear; any other program is refused;
   * every account is derived here from the trading wallet (the position and position-request
     PDAs, the token accounts), never taken on trust from the API;
   * the trading wallet must be the ONLY signer -- a transaction that needs a keeper or anyone
     else to co-sign is refused;
   * the only money that may leave the wallet is the exact collateral this order deposits, into
     this order's own position-request account; any system or token transfer to any other
     destination is refused, and so is any internal-swap (a request that moves more than the
     collateral, or that carries a Jupiter swap, is refused).
Then it signs with the trading key here, and sends to a Solana RPC, which simulates the
transaction before it is accepted. Nothing that fails a check is ever signed.

Keeper fills and best-effort stops. Jupiter uses a request/keeper model: you sign a request, and a
keeper fills it in a second transaction. So ``open`` submits the increase request and then WAITS,
polling your positions, for the keeper to fill it (a bounded time; if it does not fill, nothing
opened). The stop-loss (and optional take-profit) is placed as an on-chain trigger request, which
a keeper executes when the price reaches it. **Per Jupiter's own docs, keeper-executed stops are
best-effort and are not guaranteed, especially when the trigger is close to the liquidation
price.** This is weaker than an exchange-guaranteed stop; it is stated here and in the connect
note so the user knows.

Collateral side. To keep what is signed simple and safe, this adapter does NOT use Jupiter's
internal-swap path. A LONG is collateralised by the asset (SOL/wETH/wBTC); a SHORT by USDC. The
trading wallet must hold the right one for the side you trade; ``open`` checks and says so plainly
if it does not.

Signing is ed25519, which the standard library lacks. The audited ``cryptography`` helpers are
reused from ``adapters.phoenix`` (installed there on first use into the same private folder as
CCXT). No new core dependency is added.

Symbols: ``SOL``/``SOLUSDT``/``SOLUSDC`` all mean SOL; likewise ETH and BTC.
"""
import base64
import hashlib
import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import ROUND_DOWN, Decimal
from typing import Dict, List, Optional, Tuple

from dashboard.adapters import AdapterError, BaseAdapter, NoFillError, ProtectionError, UnknownOrderError, clean_orders, orders
# Reuse phoenix's audited, pure helpers rather than re-implementing money-critical crypto.
from dashboard.adapters.phoenix import (Signer, address, b58decode, b58encode,
                                        compact_u16, create_program_address, parse_key, short)
from dashboard.providers import jupiter_perps as provider

API = "https://perps-api.jup.ag/v2"
DEFAULT_RPC = "https://api.mainnet-beta.solana.com"

# --- programs ---------------------------------------------------------------
PERP_PROGRAM = "PERPHjGBqRHArX4DySjwM6UJHiR3sWAatqfdBS2qQJu"
COMPUTE_BUDGET = "ComputeBudget111111111111111111111111111111"
SYSTEM_PROGRAM = "11111111111111111111111111111111"
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
ATA_PROGRAM = "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL"
# Accounts that must be exactly these (verified on-chain; see the module tests).
PERPETUALS = "H4ND9aYttUVLFmNypZqLjZ52FYiGvdEB45GmwNoKEjTj"
EVENT_AUTHORITY = "37hJBDnntwqhGbK7L6M1bLyvccj4u55CCUiLPdYkiqBN"
JLP_POOL = "5BUwFW4nRbftYTDMbgxykoFWqWHPzahFSNAaaaJtVKsq"

#: asset -> (custody account, mint, decimals). The USDC entry is the short collateral.
#: Custody accounts and mints are confirmed on-chain at connect time (see ``check``).
ASSETS = {
    "SOL": ("7xS2gz2bTp3fwCC7knJvUWTEU9Tycczu6VhJYKgi1wdz",
            "So11111111111111111111111111111111111111112", 9),
    "ETH": ("AQCGyheWPLeo6Qp9WpYS9m3Qj479t7R636N9ey1rEjEn",
            "7vfCXTUXx5WJV5JADk17DUJ4ksgau7utNKj4b963voxs", 8),
    "BTC": ("5Pv3gM9JrFFH883SWAhvJC9RPYmo8UNxuFtv5bMMALkm",
            "3NZ9JMVBmGAqocybic2c7LQCJScmgsAZ6vQqTDzcqmJh", 8),
}
USDC_CUSTODY = "G18jKKXQwBbrHeiK3C9MRXhkHsLHf7XgCSisykV46EZa"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDC_DECIMALS = 6
WSOL_MINT = ASSETS["SOL"][1]

USD = Decimal(10) ** 6             # Jupiter scales USD amounts and prices by 1e6
MIN_COLLATERAL_USD = Decimal(10)   # Jupiter's minimum collateral for a new position
MAX_LEVERAGE = 250.0
FEE_RESERVE_SOL = 0.02             # left for network fees and account rent; not counted as equity
MAX_TX_BYTES = 1232
MAX_CU_LIMIT = 1_400_000
MAX_CU_PRICE = 2_000_000           # micro-lamports per unit
LOOKUP_TABLE_META = 56             # address-lookup-table addresses start here
CLOSE_SLIPPAGE_BPS = 500           # getting out matters more than the price
#: How far the order's price limit may sit from an INDEPENDENT mark, on top of the order's own
#: slippage, to allow for the two price feeds differing. Keeps the price-limit check meaningful
#: (a limit far from the true market is refused) without refusing honest orders on feed drift.
MARK_TOLERANCE_BPS = 150
CONFIRM_POLLS = 120                # 1 s apart
FILL_POLLS = 45                    # how long to wait for the keeper to fill a request
STATE_POLLS = 8

# Side (IDL enum): None=0, Long=1, Short=2. RequestChange: None=0, Increase=1, Decrease=2.
LONG, SHORT = 1, 2
INCREASE, DECREASE = 1, 2
TRIGGER = 1                         # RequestType: Market=0, Trigger=1


class Refused(AdapterError):
    """Solana or Jupiter refused the transaction: it did not execute."""


def _disc(name: str) -> bytes:
    """An Anchor instruction's 8-byte discriminator: sha256('global:<snake_case>')[:8]."""
    return hashlib.sha256(("global:" + name).encode()).digest()[:8]


def _account_disc(name: str) -> bytes:
    return hashlib.sha256(("account:" + name).encode()).digest()[:8]


IX_INCREASE = _disc("create_increase_position_market_request")
IX_DECREASE = _disc("create_decrease_position_market_request")
IX_DECREASE2 = _disc("create_decrease_position_request2")
#: perps instructions this adapter understands; anything else from the perps program is refused.
_PERP_IX = {IX_INCREASE: "increase", IX_DECREASE: "decrease", IX_DECREASE2: "trigger"}


# ---------------------------------------------------------------------- addresses

def market_symbol(symbol: str) -> str:
    s = (symbol or "").strip().upper()
    for q in ("USDT", "USDC"):
        if s.endswith(q) and len(s) > len(q):
            return s[: -len(q)]
    return s


def find_pda(seeds: Tuple[bytes, ...], program: str) -> str:
    for bump in range(255, -1, -1):
        found = create_program_address(list(seeds) + [bytes([bump])], program)
        if found:
            return found
    raise AdapterError("no program address for these seeds")


def ata(owner: str, mint: str, token_program: str = TOKEN_PROGRAM) -> str:
    """The associated token account for ``owner`` and ``mint``."""
    return find_pda((b58decode(owner), b58decode(token_program), b58decode(mint)), ATA_PROGRAM)


def position_pda(wallet: str, custody: str, collateral_custody: str, side: int) -> str:
    return find_pda((b"position", b58decode(wallet), b58decode(JLP_POOL), b58decode(custody),
                     b58decode(collateral_custody), bytes([side])), PERP_PROGRAM)


def position_request_pda(position: str, counter: int, change: int) -> str:
    return find_pda((b"position_request", b58decode(position),
                     int(counter).to_bytes(8, "little"), bytes([change])), PERP_PROGRAM)


# ---------------------------------------------------------------------- versioned transaction
#
# The API returns a base64 Solana transaction. It is a v0 (versioned) message, so some accounts
# come from on-chain address-lookup tables. Decoding resolves those tables and produces, for every
# account an instruction names, its pubkey and whether it signs / is writable -- which the vetting
# below relies on. Nothing here is rebuilt: the exact message bytes are what gets signed.

def _ru16(buf: bytes, i: int) -> Tuple[int, int]:
    n = shift = 0
    while True:
        b = buf[i]
        i += 1
        n |= (b & 0x7F) << shift
        if not b & 0x80:
            return n, i
        shift += 7


class Tx:
    """A decoded transaction: its message bytes (what is signed) and its instructions."""

    def __init__(self, raw: bytes):
        self.raw = raw
        n_sigs, i = _ru16(raw, 0)
        self.n_sigs = n_sigs
        i += n_sigs * 64
        self.msg_start = i
        self.msg = raw[i:]
        head = raw[i]
        self.versioned = bool(head & 0x80)
        if self.versioned:
            if head & 0x7F != 0:
                raise AdapterError("the transaction uses a message version this adapter does not read")
            i += 1
        self.num_required_sigs = raw[i]
        self.ro_signed = raw[i + 1]
        self.ro_unsigned = raw[i + 2]
        i += 3
        n_keys, i = _ru16(raw, i)
        self.static_keys = [b58encode(raw[i + 32 * k:i + 32 * (k + 1)]) for k in range(n_keys)]
        i += 32 * n_keys
        i += 32                                    # recent blockhash
        n_ix, i = _ru16(raw, i)
        self.ix: List[Dict] = []
        for _ in range(n_ix):
            prog_idx = raw[i]
            i += 1
            n_acc, i = _ru16(raw, i)
            accts = list(raw[i:i + n_acc])
            i += n_acc
            dlen, i = _ru16(raw, i)
            data = raw[i:i + dlen]
            i += dlen
            self.ix.append({"prog": prog_idx, "accts": accts, "data": data})
        self.lookups: List[Dict] = []
        if self.versioned:
            n_lk, i = _ru16(raw, i)
            for _ in range(n_lk):
                key = b58encode(raw[i:i + 32])
                i += 32
                nw, i = _ru16(raw, i)
                writable = list(raw[i:i + nw])
                i += nw
                nr, i = _ru16(raw, i)
                readonly = list(raw[i:i + nr])
                i += nr
                self.lookups.append({"key": key, "writable": writable, "readonly": readonly})

    def resolve(self, load_table) -> Tuple[List[str], List[bool], List[bool]]:
        """Full account list with signer/writable flags. ``load_table(addr)`` returns a table's
        address list (read from the chain)."""
        keys = list(self.static_keys)
        signer = [k < self.num_required_sigs for k in range(len(keys))]
        n_static = len(self.static_keys)
        writable = []
        for k in range(n_static):
            if k < self.num_required_sigs:
                writable.append(k < self.num_required_sigs - self.ro_signed)
            else:
                writable.append(k < n_static - self.ro_unsigned)
        wr, ro = [], []
        for lk in self.lookups:
            table = load_table(lk["key"])
            for j in lk["writable"]:
                if j >= len(table):
                    raise AdapterError("a lookup table does not contain an account the transaction names")
                wr.append(table[j])
            for j in lk["readonly"]:
                if j >= len(table):
                    raise AdapterError("a lookup table does not contain an account the transaction names")
                ro.append(table[j])
        keys += wr + ro
        signer += [False] * (len(wr) + len(ro))
        writable += [True] * len(wr) + [False] * len(ro)
        return keys, signer, writable


# ---------------------------------------------------------------------- borsh reads

class _Bytes:
    """Borsh, read strictly: past the 8-byte discriminator, every byte must be accounted for."""

    def __init__(self, data: bytes):
        self.d, self.i = data, 8

    def u8(self) -> int:
        if self.i >= len(self.d):
            raise AdapterError("a perps instruction has fewer data bytes than its layout")
        v = self.d[self.i]
        self.i += 1
        return v

    def u64(self) -> int:
        if self.i + 8 > len(self.d):
            raise AdapterError("a perps instruction has fewer data bytes than its layout")
        v = int.from_bytes(self.d[self.i:self.i + 8], "little")
        self.i += 8
        return v

    def opt(self, read):
        return read() if self.u8() else None

    def bool_(self) -> bool:
        v = self.u8()
        if v > 1:
            raise AdapterError("a perps instruction has a malformed true/false field")
        return bool(v)

    def done(self):
        if self.i != len(self.d):
            raise AdapterError("a perps instruction carries more data bytes than its layout")


def _decode_increase(data: bytes) -> Dict:
    r = _Bytes(data)
    out = {"size_usd": r.u64(), "collateral": r.u64(), "side": r.u8(), "slippage": r.u64(),
           "min_out": r.opt(r.u64), "counter": r.u64()}
    r.done()
    return out


def _decode_decrease(data: bytes) -> Dict:
    r = _Bytes(data)
    out = {"collateral_usd": r.u64(), "size_usd": r.u64(), "slippage": r.u64(),
           "min_out": r.opt(r.u64), "entire": r.opt(r.bool_), "counter": r.u64()}
    r.done()
    return out


def _decode_trigger(data: bytes) -> Dict:
    r = _Bytes(data)
    out = {"collateral_usd": r.u64(), "size_usd": r.u64(), "request_type": r.u8(),
           "slippage": r.opt(r.u64), "min_out": r.opt(r.u64), "trigger": r.opt(r.u64),
           "above": r.opt(r.bool_), "entire": r.opt(r.bool_), "counter": r.u64()}
    r.done()
    return out


# ---------------------------------------------------------------------- units

def _dec(v) -> Decimal:
    return Decimal(str(v))


def to_usd(price: float) -> int:
    return int((_dec(price) * USD).to_integral_value(ROUND_DOWN))


def from_usd(raw: int) -> float:
    return float(_dec(raw) / USD)


def to_base(qty: float, decimals: int) -> int:
    return int((_dec(qty) * (Decimal(10) ** decimals)).to_integral_value(ROUND_DOWN))


def from_base(raw, decimals: int) -> float:
    return float(_dec(raw) / (Decimal(10) ** decimals))


# ---------------------------------------------------------------------- the adapter

class Adapter(BaseAdapter):
    label = "Jupiter Perps"

    def __init__(self, connection: Dict, secret: Dict[str, str]):
        super().__init__(connection, secret)
        self.wallet = address((secret.get("api_key") or "").strip())
        if not (secret.get("secret") or "").strip():
            raise AdapterError("Jupiter Perps needs the trading wallet's secret key: the key of the "
                               "DEDICATED wallet you funded for trading here (base58, or the Solana "
                               "CLI's list of 64 numbers). Never your main wallet.")
        signer = Signer(*parse_key(secret["secret"]))
        if b58encode(signer.public) != self.wallet:
            raise AdapterError("the trading key does not match the wallet address given. Use the "
                               "secret key of that exact dedicated wallet.")
        self._signer = signer
        self.rpc_url = (secret.get("password") or DEFAULT_RPC).strip()
        if not self.rpc_url.startswith("https://"):
            raise AdapterError("the Solana RPC address must start with https://")
        self.secret = {"api_key": self.wallet}     # the key lives in the signer, nowhere else
        self._custody_ok = False
        self._tables: Dict[str, List[str]] = {}
        self._sleep = time.sleep

    # ------------------------------------------------------------------ transport

    def _api(self, method: str, path: str, params: Optional[Dict] = None, body=None):
        url = API + "/" + path
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                     method=method, headers={"Content-Type": "application/json",
                                                             "User-Agent": "opentradingagents/0.1"})
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            detail = (e.read() or b"").decode(errors="replace")[:300]
            raise AdapterError(f"Jupiter {path} failed ({e.code}): {detail}") from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise AdapterError(f"Jupiter {path} failed: {getattr(e, 'reason', e)}") from None

    def _rpc(self, method: str, params: List):
        req = urllib.request.Request(self.rpc_url, method="POST", headers={
            "Content-Type": "application/json", "User-Agent": "opentradingagents/0.1"},
            data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode())
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                out = json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            raise AdapterError(f"Solana RPC {method} failed ({e.code})") from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            why = str(getattr(e, "reason", e)).replace(self.rpc_url, "<rpc>")
            raise AdapterError(f"Solana RPC {method} failed: {why}") from None
        err = out.get("error")
        if err:
            if method == "sendTransaction":
                raise Refused(str((err or {}).get("message") or err))
            raise AdapterError(f"Solana RPC {method}: {(err or {}).get('message', err)}")
        return out.get("result")

    def _load_table(self, addr: str) -> List[str]:
        """An address-lookup table's address list, read from the chain (and cached)."""
        if addr in self._tables:
            return self._tables[addr]
        res = self._rpc("getAccountInfo", [addr, {"encoding": "base64", "commitment": "confirmed"}]) or {}
        v = res.get("value") or {}
        try:
            data = base64.b64decode((v.get("data") or [""])[0])
        except (ValueError, TypeError):
            data = b""
        if len(data) < LOOKUP_TABLE_META or (len(data) - LOOKUP_TABLE_META) % 32 != 0:
            raise AdapterError(f"a lookup table the transaction uses ({short(addr)}) could not be read")
        addrs = [b58encode(data[o:o + 32]) for o in range(LOOKUP_TABLE_META, len(data), 32)]
        self._tables[addr] = addrs
        return addrs

    def _phoenix_style_account(self, addr: str, length: int, name: str) -> bytes:
        res = self._rpc("getAccountInfo", [addr, {"encoding": "base64", "commitment": "confirmed",
                                                  "dataSlice": {"offset": 0, "length": length}}]) or {}
        v = res.get("value") or {}
        try:
            data = base64.b64decode((v.get("data") or [""])[0])
        except (ValueError, TypeError):
            data = b""
        if v.get("owner") != PERP_PROGRAM or len(data) < length or data[:8] != _account_disc(name):
            raise AdapterError(f"Solana does not show {short(addr)} as a Jupiter {name} account")
        return data

    def _verify_custodies(self) -> None:
        """Confirm, on the chain, that each market's custody is Jupiter's, in the JLP pool, with
        the mint and decimals this adapter expects. A compromised API cannot then point an order
        at a different market or token."""
        if self._custody_ok:
            return
        for sym, (cust, mint, dec) in {**ASSETS, "USDC": (USDC_CUSTODY, USDC_MINT, USDC_DECIMALS)}.items():
            data = self._phoenix_style_account(cust, 105, "Custody")
            if b58encode(data[8:40]) != JLP_POOL or b58encode(data[40:72]) != mint or data[104] != dec:
                raise AdapterError(f"Jupiter's {sym} custody on Solana does not match what this "
                                   f"adapter expects (pool, mint or decimals); nothing was signed")
        self._custody_ok = True

    # ------------------------------------------------------------------ vetting + signing

    def _vet(self, tx: Tx, action: str, want: Dict) -> None:
        """Refuse, before anything is signed, a transaction that does anything other than exactly
        this ``action``. Raises AdapterError on the first thing that is not expected."""
        if tx.n_sigs != 1 or tx.num_required_sigs != 1:
            raise AdapterError(f"refused to sign the {action}: the transaction needs "
                               f"{max(tx.n_sigs, tx.num_required_sigs)} signatures, not just the "
                               f"trading wallet's. A keeper or someone else would have to co-sign it.")
        keys, signer, writable = tx.resolve(self._load_table)
        if not keys or keys[0] != self.wallet or not signer[0]:
            raise AdapterError(f"refused to sign the {action}: the trading wallet is not the fee "
                               f"payer and sole signer")
        if any(signer[i] and keys[i] != self.wallet for i in range(len(keys))):
            raise AdapterError(f"refused to sign the {action}: another account is marked as a signer")
        wsol = ata(self.wallet, WSOL_MINT)
        # Pre-scan the perps instructions for their position-request PDAs (each has a random
        # counter in its data), so that any associated-token account created for a request's own
        # collateral account is recognised as one this adapter derived, not a foreign owner.
        req_owners = self._request_owners(tx, keys, want)
        mark = self._independent_mark(want["asset"])      # NOT from the API that built this tx
        counts = {"increase": 0, "decrease": 0}
        legs_seen: set = set()
        collateral_total = size_total = 0
        for ix in tx.ix:
            prog = keys[ix["prog"]]
            accts = [(keys[i], signer[i], writable[i]) for i in ix["accts"]]
            data = ix["data"]
            if prog == COMPUTE_BUDGET:
                self._vet_compute(data, action)
            elif prog == SYSTEM_PROGRAM:
                self._vet_system(data, accts, wsol, action)
            elif prog in (TOKEN_PROGRAM,):
                self._vet_token(data, accts, wsol, action)
            elif prog == ATA_PROGRAM:
                self._vet_ata(data, accts, req_owners, action)
            elif prog == PERP_PROGRAM:
                r = self._vet_perp(data, accts, action, want, mark)
                if r["name"] == "increase":
                    counts["increase"] += 1
                    collateral_total += r["collateral"]
                    size_total += r["size"]
                elif r["name"] == "decrease":
                    counts["decrease"] += 1
                elif r["name"] == "trigger":
                    if r["leg"] in legs_seen:
                        raise AdapterError(f"refused to sign the {action}: it places two {r['leg']} "
                                           f"triggers. Nothing was sent")
                    legs_seen.add(r["leg"])
            else:
                raise AdapterError(f"refused to sign the {action}: it calls program {short(prog)}, "
                                   f"which is not one this adapter allows. Nothing was sent")
        # Totals across ALL instructions, so no second order can slip through alongside the first.
        if action == "entry":
            if collateral_total > want["collateral_max"]:
                raise AdapterError(f"refused to sign the entry: its instructions move {collateral_total} "
                                   f"collateral units in total, more than the {want['collateral_max']} this "
                                   f"order deposits. Nothing was sent")
            if size_total > want["size_usd_max"]:
                raise AdapterError(f"refused to sign the entry: its instructions open "
                                   f"{from_usd(size_total):g} USD in total, more than the "
                                   f"{from_usd(want['size_usd_max']):g} this order asked for. Nothing was sent")
            if counts["increase"] != 1:
                raise AdapterError(f"refused to sign the entry: it must contain exactly one increase, "
                                   f"not {counts['increase']}. Nothing was sent")
        elif action == "close":
            if counts["decrease"] != 1:
                raise AdapterError(f"refused to sign the close: it must contain exactly one close, "
                                   f"not {counts['decrease']}. Nothing was sent")
        elif action == "stop":
            if legs_seen != set(want.get("legs") or {}):
                raise AdapterError(f"refused to sign the stop: it places {sorted(legs_seen) or 'no'} "
                                   f"triggers, not the {sorted(set(want.get('legs') or {}))} asked for. "
                                   f"Nothing was sent")
        if counts["increase"] + counts["decrease"] + len(legs_seen) < 1:
            raise AdapterError(f"refused to sign the {action}: it contains no Jupiter perps "
                               f"instruction. Nothing was sent")

    def _independent_mark(self, asset: str) -> float:
        """A mark price from a feed that did NOT build this transaction (Jupiter's public chart
        service), to check the order's price limit against. Fail safe: refuse if it cannot be read."""
        try:
            px = float(provider.mark(asset))
        except Exception:  # noqa: BLE001 - any read failure must fail safe, not pass unchecked
            px = 0.0
        if not px > 0:
            raise AdapterError(f"could not read an independent {asset} price to check the order's "
                               f"price limit, so nothing was signed")
        return px

    @staticmethod
    def _price_in_band(limit_raw: int, ref_price: float, bps: int, buy: bool) -> bool:
        """Is the order's price limit on the safe side of ``ref_price``? A buy may not pay more
        than ref+(slippage+tolerance); a sell may not take less than ref-(slippage+tolerance)."""
        if limit_raw <= 0 or ref_price <= 0:
            return False
        frac = (int(bps) + MARK_TOLERANCE_BPS) / 10_000.0
        limit = from_usd(limit_raw)
        return limit <= ref_price * (1 + frac) if buy else limit >= ref_price * (1 - frac)

    def _vet_compute(self, data: bytes, action: str) -> None:
        if data[:1] == b"\x02" and len(data) == 5 and int.from_bytes(data[1:], "little") <= MAX_CU_LIMIT:
            return
        if data[:1] == b"\x03" and len(data) == 9 and int.from_bytes(data[1:], "little") <= MAX_CU_PRICE:
            return
        raise AdapterError(f"refused to sign the {action}: a compute-budget instruction asks for "
                           f"more than this adapter allows")

    def _vet_system(self, data: bytes, accts, wsol: str, action: str) -> None:
        # Only a lamport transfer into the wallet's own wrapped-SOL account is allowed (wrapping
        # SOL collateral for a long). Everything else from the system program is refused.
        if len(data) >= 4 and int.from_bytes(data[:4], "little") == 2:   # Transfer
            if len(accts) >= 2 and accts[0][0] == self.wallet and accts[1][0] == wsol:
                return
            raise AdapterError(f"refused to sign the {action}: a SOL transfer would send lamports "
                               f"somewhere other than the trading wallet's own account")
        raise AdapterError(f"refused to sign the {action}: an unexpected system-program instruction")

    def _vet_token(self, data: bytes, accts, wsol: str, action: str) -> None:
        kind = data[0] if data else -1
        if kind == 17 and accts and accts[0][0] == wsol:            # SyncNative on our WSOL account
            return
        if kind == 9 and len(accts) >= 3 and accts[0][0] == wsol \
                and accts[1][0] == self.wallet and accts[2][0] == self.wallet:   # CloseAccount -> wallet
            return
        raise AdapterError(f"refused to sign the {action}: an unexpected token-program instruction "
                           f"(only wrapping/unwrapping the wallet's own SOL is allowed)")

    def _request_owners(self, tx: Tx, keys, want: Dict) -> set:
        """{trading wallet} plus the position-request PDA of every perps instruction in the
        transaction (its counter is read from the instruction's own data)."""
        owners = {self.wallet}
        asset, side = want.get("asset"), want.get("side")
        if asset not in ASSETS or side not in (LONG, SHORT):
            return owners
        cust = ASSETS[asset][0]
        coll_cust = cust if side == LONG else USDC_CUSTODY
        pos = position_pda(self.wallet, cust, coll_cust, side)
        for ix in tx.ix:
            if keys[ix["prog"]] != PERP_PROGRAM:
                continue
            name = _PERP_IX.get(bytes(ix["data"][:8]))
            if name is None:
                continue
            dec = {"increase": _decode_increase, "decrease": _decode_decrease,
                   "trigger": _decode_trigger}[name]
            change = INCREASE if name == "increase" else DECREASE
            owners.add(position_request_pda(pos, dec(ix["data"])["counter"], change))
        return owners

    def _vet_ata(self, data: bytes, accts, req_owners: set, action: str) -> None:
        if data not in (b"", b"\x00", b"\x01"):                      # Create / CreateIdempotent only
            raise AdapterError(f"refused to sign the {action}: an unexpected associated-token instruction")
        if len(accts) < 4 or accts[0][0] != self.wallet:
            raise AdapterError(f"refused to sign the {action}: a token account is created by someone "
                               f"other than the trading wallet")
        owner, mint = accts[2][0], accts[3][0]
        if owner not in req_owners or accts[1][0] != ata(owner, mint):
            raise AdapterError(f"refused to sign the {action}: a token account is created for an "
                               f"account that is not the wallet or this order's position request")

    def _vet_perp(self, data: bytes, accts, action: str, want: Dict, mark: float) -> Dict:
        name = _PERP_IX.get(bytes(data[:8]))
        if name is None:
            raise AdapterError(f"refused to sign the {action}: a Jupiter perps instruction "
                               f"({bytes(data[:8]).hex()}) that this adapter does not allow")
        if action == "entry" and name not in ("increase", "trigger"):
            raise AdapterError(f"refused to sign the {action}: it contains a {name} instruction")
        if action == "close" and name != "decrease":
            raise AdapterError(f"refused to sign the {action}: it contains a {name} instruction")
        if action == "stop" and name != "trigger":
            raise AdapterError(f"refused to sign the {action}: it contains a {name} instruction")

        def pin(i: int, expect: str, what: str, must_write=False, must_sign=False):
            key, signs, writes = accts[i]
            if key != expect:
                raise _bad(f"names {short(key)} where the {what} ({short(expect)}) belongs")
            if must_sign and not signs:
                raise _bad(f"does not have the {what} sign")
            if not must_sign and signs:
                raise _bad(f"makes the {what} a signer")
            if must_write and not writes:
                raise _bad(f"does not mark the {what} writable")

        def _bad(msg: str):
            return AdapterError(f"refused to sign the {action}: its {name} instruction {msg}. Nothing was sent")

        asset = want["asset"]
        cust, mint, dec = ASSETS[asset]
        if name == "increase":
            f = _decode_increase(data)
            if len(accts) != 16:
                raise _bad(f"has {len(accts)} accounts, not the 16 its layout has")
            side = want["side"]
            coll_cust = cust if side == LONG else USDC_CUSTODY
            in_mint = mint if side == LONG else USDC_MINT
            pos = position_pda(self.wallet, cust, coll_cust, side)
            preq = position_request_pda(pos, f["counter"], INCREASE)
            pin(0, self.wallet, "trading wallet", must_write=True, must_sign=True)
            pin(1, ata(self.wallet, in_mint), "funding account", must_write=True)
            pin(2, PERPETUALS, "perpetuals account")
            pin(3, JLP_POOL, "JLP pool")
            pin(4, pos, "position", must_write=True)
            pin(5, preq, "position request", must_write=True)
            pin(6, ata(preq, in_mint), "position-request token account", must_write=True)
            pin(7, cust, f"{asset} custody")
            pin(8, coll_cust, "collateral custody")
            pin(9, in_mint, "input mint")
            self._pin_tail(accts, 11, _bad)
            if f["side"] != side:
                raise _bad("is for the wrong side")
            if f["min_out"] is not None:
                raise _bad("carries an internal swap (jupiterMinimumOut), which this adapter does not allow")
            if f["collateral"] <= 0:
                raise _bad("moves no collateral")
            if f["size_usd"] <= 0:
                raise _bad("opens a position of no size")
            if f["collateral"] > want["collateral_max"]:
                raise _bad(f"moves {f['collateral']} collateral units, more than the {want['collateral_max']} "
                           f"this order deposits")
            if f["size_usd"] > want["size_usd_max"]:
                raise _bad(f"opens a position of {from_usd(f['size_usd']):g} USD, more than the "
                           f"{from_usd(want['size_usd_max']):g} this order asked for")
            if not self._price_in_band(f["slippage"], mark, want.get("slippage_bps", 0), buy=(side == LONG)):
                raise _bad(f"has a fill price limit of {from_usd(f['slippage']):g} USD, outside the slippage "
                           f"band around the {mark:g} USD market price")
            return {"name": "increase", "collateral": f["collateral"], "size": f["size_usd"]}
        else:
            f = _decode_trigger(data) if name == "trigger" else _decode_decrease(data)
            n = 18 if name == "trigger" else 16
            if len(accts) != n:
                raise _bad(f"has {len(accts)} accounts, not the {n} its layout has")
            side = want["side"]
            coll_cust = cust if side == LONG else USDC_CUSTODY
            recv_mint = mint if side == LONG else USDC_MINT
            pos = position_pda(self.wallet, cust, coll_cust, side)
            preq = position_request_pda(pos, f["counter"], DECREASE)
            pin(0, self.wallet, "trading wallet", must_write=True, must_sign=True)
            pin(1, ata(self.wallet, recv_mint), "receiving account", must_write=True)
            pin(2, PERPETUALS, "perpetuals account")
            pin(3, JLP_POOL, "JLP pool")
            pin(4, pos, "position")
            pin(5, preq, "position request", must_write=True)
            pin(6, ata(preq, recv_mint), "position-request token account", must_write=True)
            pin(7, cust, f"{asset} custody")
            # The close side is a sell for a long position and a buy for a short position.
            buy = (side == SHORT)
            if name == "trigger":
                self._pin_readonly(accts, 8, "doves price account", _bad)
                self._pin_readonly(accts, 9, "pythnet price account", _bad)
                pin(10, coll_cust, "collateral custody")
                pin(11, recv_mint, "desired mint")
                tail = 13
                if f["request_type"] != TRIGGER:
                    raise _bad("is not a trigger (stop/target) request")
                leg = self._check_trigger(f, want, side, _bad)
                if f["slippage"] is not None and not self._price_in_band(
                        f["slippage"], from_usd(f["trigger"]), want.get("slippage_bps", 0), buy=buy):
                    raise _bad(f"has a fill price limit of {from_usd(f['slippage']):g} USD, outside the "
                               f"slippage band around its {from_usd(f['trigger']):g} USD trigger")
                self._pin_tail(accts, tail, _bad)
                if f["min_out"] is not None:
                    raise _bad("carries an internal swap (jupiterMinimumOut), which this adapter does not allow")
                return {"name": "trigger", "leg": leg}
            pin(8, coll_cust, "collateral custody")
            pin(9, recv_mint, "desired mint")
            tail = 11
            if f["entire"] is not True:
                raise _bad("does not close the whole position")
            if not self._price_in_band(f["slippage"], mark, want.get("slippage_bps", 0), buy=buy):
                raise _bad(f"has a fill price limit of {from_usd(f['slippage']):g} USD, outside the slippage "
                           f"band around the {mark:g} USD market price")
            self._pin_tail(accts, tail, _bad)
            if f["min_out"] is not None:
                raise _bad("carries an internal swap (jupiterMinimumOut), which this adapter does not allow")
            return {"name": "decrease"}

    def _check_trigger(self, f: Dict, want: Dict, side: int, _bad) -> str:
        if f["entire"] is not True:
            raise _bad("does not cover the whole position")
        trig = f["trigger"]
        if trig is None or f["above"] is None:
            raise _bad("has no trigger price or direction")
        legs = want.get("legs") or {}
        matched = None
        for kind, price in legs.items():           # kind is 'sl' or 'tp'
            want_above = (side == SHORT) if kind == "sl" else (side == LONG)
            lo, hi = to_usd(price * 0.98), to_usd(price * 1.02)
            if f["above"] == want_above and lo <= trig <= hi:
                matched = kind
                break
        if matched is None:
            raise _bad(f"triggers at {from_usd(trig):g} USD, not a stop or target this order asked for")
        return matched

    def _pin_tail(self, accts, start: int, _bad) -> None:
        """The fixed program accounts every request instruction ends with. ``start`` is the index
        of the token program (the referral slot just before it is read-only and not pinned, since a
        read-only, non-signing account cannot move money or authorise anything)."""
        self._pin_readonly(accts, start - 1, "referral", _bad)
        for off, (expect, what) in enumerate(((TOKEN_PROGRAM, "token program"),
                                              (ATA_PROGRAM, "associated-token program"),
                                              (SYSTEM_PROGRAM, "system program"),
                                              (EVENT_AUTHORITY, "event authority"),
                                              (PERP_PROGRAM, "perps program"))):
            key, signs, _ = accts[start + off]
            if key != expect:
                raise _bad(f"names {short(key)} where the {what} belongs")
            if signs:
                raise _bad(f"makes the {what} a signer")

    @staticmethod
    def _pin_readonly(accts, i: int, what: str, _bad) -> None:
        """An account the order only READS (an oracle price feed, the optional referral): it
        must be neither a signer nor writable. Its address is not pinned here - the oracle
        addresses live in the custody account on chain - but a read-only, non-signing account
        cannot be changed by this transaction, whatever it is."""
        if i < 0 or i >= len(accts):
            raise _bad(f"has no {what} where its layout has one")
        _, signs, writes = accts[i]
        if signs:
            raise _bad(f"makes the {what} a signer")
        if writes:
            raise _bad(f"marks the {what} writable")

    def _send(self, action: str, serialized_b64: str, want: Dict) -> Tuple[str, bool]:
        """Decode, vet, sign here, send through the RPC. Returns (signature, landed)."""
        try:
            raw = base64.b64decode(serialized_b64)
        except (ValueError, TypeError):
            raise AdapterError(f"Jupiter returned a {action} transaction that could not be read") from None
        tx = Tx(raw)
        self._vet(tx, action, want)
        sig = self._signer.sign(tx.msg)
        signed = compact_u16(1) + sig + tx.msg
        if len(signed) > MAX_TX_BYTES:
            raise AdapterError(f"the {action} transaction is {len(signed)} bytes, over Solana's {MAX_TX_BYTES}")
        txid = b58encode(sig)
        bh = self._rpc("getLatestBlockhash", [{"commitment": "confirmed"}])["value"]
        try:
            self._rpc("sendTransaction", [base64.b64encode(signed).decode(),
                                          {"encoding": "base64", "preflightCommitment": "confirmed"}])
        except Refused:
            raise
        except AdapterError:
            pass                               # a lost reply is not a lost transaction
        return txid, self._confirm(txid, int(bh["lastValidBlockHeight"]))

    def _confirm(self, txid: str, last_valid: int) -> bool:
        """Whether the sent transaction landed. The signature is its ID, fixed before sending: it
        either confirms, fails on chain (Refused), or provably cannot land once its blockhash
        expires (False). A failed read here says nothing about the transaction, so it is read
        again; if no answer comes in time the outcome is unknown (an ambiguous error)."""
        for _ in range(CONFIRM_POLLS):
            try:
                st = (self._rpc("getSignatureStatuses", [[txid]]) or {}).get("value", [None])[0]
                if st and st.get("err"):
                    raise Refused(f"the transaction failed on chain: {st['err']}")
                if st and st.get("confirmationStatus") in ("confirmed", "finalized"):
                    return True
                if st is None and int(self._rpc("getBlockHeight", [{"commitment": "confirmed"}]) or 0) > last_valid:
                    return False
            except Refused:
                raise
            except AdapterError:
                pass
            self._sleep(1.0)
        err = AdapterError(f"Solana did not confirm transaction {txid} in time; it may still land. "
                           f"Check your Jupiter positions")
        err.ambiguous = True
        raise err

    # ------------------------------------------------------------------ reads

    def _positions(self) -> List[Dict]:
        res = self._api("GET", "positions", {"walletAddress": self.wallet}) or {}
        return res.get("dataList") or []

    def _find(self, symbol: str) -> Optional[Dict]:
        name = market_symbol(symbol)
        for p in self._positions():
            if str(p.get("asset", "")).upper() == name and float(p.get("sizeTokenAmount") or 0) != 0:
                return p
        return None

    def _mark(self, symbol: str) -> float:
        name = market_symbol(symbol)
        res = self._api("GET", "market-stats", {"mint": ASSETS[name][1]}) or {}
        px = res.get("price")
        if px is None:
            raise AdapterError(f"Jupiter has no mark price for {name} right now")
        return float(px)

    def _wallet_usd(self) -> Tuple[float, float]:
        """(free wallet value, open positions value) in USD."""
        lamports = (self._rpc("getBalance", [self.wallet, {"commitment": "confirmed"}]) or {}).get("value")
        if not isinstance(lamports, (int, float)) or isinstance(lamports, bool):
            raise AdapterError("the wallet's SOL balance could not be read, so its value is unknown")
        sol_free = max(0.0, lamports / 1e9 - FEE_RESERVE_SOL)
        held = {WSOL_MINT: sol_free}
        res = self._rpc("getTokenAccountsByOwner", [self.wallet, {"programId": TOKEN_PROGRAM},
                                                    {"encoding": "jsonParsed", "commitment": "confirmed"}]) or {}
        for acc in res.get("value") or []:
            info = (((acc.get("account") or {}).get("data") or {}).get("parsed") or {}).get("info") or {}
            mint = info.get("mint")
            ta = info.get("tokenAmount") or {}
            amt = ta.get("uiAmount")
            if amt is None and ta.get("uiAmountString") is not None:
                amt = ta["uiAmountString"]
            if mint and amt is None:
                raise AdapterError("a token balance in the wallet could not be read, so its value is unknown")
            if mint:
                held[mint] = held.get(mint, 0.0) + float(amt)
        free = held.get(USDC_MINT, 0.0)
        for sym, (_, mint, _dec) in ASSETS.items():
            if held.get(mint):   # a price that cannot be read raises: never valued at 0
                free += held[mint] * self._mark(sym)
        positions = 0.0
        for p in self._positions():
            v = p.get("valueUsd")
            try:
                v = None if isinstance(v, bool) else float(v)
            except (TypeError, ValueError):
                v = None
            if v is None or not math.isfinite(v):
                raise AdapterError("an open position has no readable value, so the balance is unknown")
            positions += v
        return free, positions

    # ------------------------------------------------------------------ account

    def check(self) -> Dict:
        self._verify_custodies()
        lamports = (self._rpc("getBalance", [self.wallet, {"commitment": "confirmed"}]) or {}).get("value") or 0
        if lamports / 1e9 < FEE_RESERVE_SOL:
            raise AdapterError(f"the trading wallet {short(self.wallet)} needs at least {FEE_RESERVE_SOL} SOL "
                               f"for network fees; it has {lamports / 1e9:g}")
        free, positions = self._wallet_usd()
        return {"ok": True, "balance": round(free + positions, 2), "currency": "USD",
                "account": f"dedicated wallet {short(self.wallet)}"}

    def balance(self, symbol: str) -> float:
        free, positions = self._wallet_usd()
        return free + positions

    def free_margin(self, symbol: str) -> float:
        free, _ = self._wallet_usd()
        return max(free, 0.0)

    def market(self, symbol: str) -> Optional[Dict]:
        name = market_symbol(symbol)
        if name not in ASSETS:
            return None
        return {"base": name, "quote": "USDC", "kind": "perp",
                "tick": 0.01, "lot": float(Decimal(10) ** -ASSETS[name][2]),
                "min_notional": float(MIN_COLLATERAL_USD), "max_leverage": MAX_LEVERAGE}

    def price(self, symbol: str) -> float:
        return self._mark(symbol)

    def round_qty(self, symbol: str, qty: float) -> float:
        dec = ASSETS[market_symbol(symbol)][2]
        base = to_base(max(qty, 0.0), dec)
        return from_base(base, dec) if base >= 1 else 0.0

    # ------------------------------------------------------------------ positions

    def position(self, symbol: str) -> Optional[Dict]:
        p = self._find(symbol)
        if p is None:
            return None
        side = "long" if str(p.get("side", "")).lower() == "long" else "short"
        liq = float(p.get("liquidationPriceUsd") or 0.0)
        qty = abs(float(p.get("sizeTokenAmount") or 0.0))
        out = {"side": side, "qty": qty, "entry": float(p.get("entryPriceUsd") or 0.0),
               "liquidation": liq if liq > 0 else None,
               "unrealized_pnl": float(p.get("pnlAfterFeesUsd") or 0.0)}
        # resting trigger legs ride along inside the same position row this read already fetched (no
        # extra venue call). Display only: wrapped so a malformed row can never make position() fail.
        # The row carries tpslRequests, so set "orders" (even empty) to say the venue has these
        # triggers; an "entire position" leg closes the whole size, so its qty is the position's qty.
        try:
            if "tpslRequests" in p:
                legs = []
                for t in p.get("tpslRequests") or []:
                    if not isinstance(t, dict):
                        raise ValueError("unreadable trigger row")   # unknown, never "no stop"
                    rt = str(t.get("requestType")).lower()
                    legs.append({"kind": "take_profit" if rt == "tp" else "stop" if rt == "sl" else rt,
                                 "trigger": t.get("triggerPrice"),
                                 "qty": qty if t.get("entirePosition") else None,
                                 "order_id": t.get("positionRequestPubkey"), "status": t.get("status")})
                cleaned = clean_orders(legs)
                if cleaned is not None:
                    out["orders"] = cleaned
        except Exception:
            out.pop("orders", None)
        return out

    def exit_fills(self, symbol: str, side: str, since_ms: int) -> Optional[Dict]:
        """Decrease trades since ``since_ms`` on this market, with Jupiter's own net PnL."""
        name = market_symbol(symbol)
        res = self._api("GET", "trades", {"walletAddress": self.wallet, "action": "Decrease",
                                          "mint": ASSETS[name][1]}) or {}
        qty = cost = fee = pnl = 0.0
        got = False
        for t in res.get("dataList") or []:
            if int(t.get("createdTime") or 0) * 1000 < since_ms:
                continue
            if str(t.get("side", "")).lower() != side:
                continue
            q = abs(float(t.get("size") or 0.0))
            if q <= 0:
                continue
            got = True
            qty += q
            cost += q * float(t.get("price") or 0.0)
            fee += float(t.get("fee") or 0.0)
            pnl += float(t.get("pnl") or 0.0)
        if not got or qty <= 0:
            return None
        return {"price": cost / qty, "qty": qty, "fee": round(fee, 6), "pnl": round(pnl, 6)}

    # ------------------------------------------------------------------ orders

    def open(self, symbol: str, side: str, qty: float, stop: float, target: Optional[float],
             leverage: float, margin_mode: str, max_slippage_pct: float = 0.2) -> Dict:
        self._verify_custodies()
        name = market_symbol(symbol)
        if name not in ASSETS:
            raise AdapterError(f"{symbol} is not a Jupiter perps market (have {', '.join(ASSETS)})")
        if self._find(symbol) is not None:
            raise AdapterError(f"there is already a Jupiter position in {name}; close it first so this "
                               f"one is not added to it")
        long = side == "long"
        side_i = LONG if long else SHORT
        _, mint, dec = ASSETS[name]
        price = self._mark(symbol)
        lev = max(1.0, min(float(leverage), MAX_LEVERAGE))
        notional_usd = _dec(qty) * _dec(price)
        collateral_usd = notional_usd / _dec(lev)
        if collateral_usd < MIN_COLLATERAL_USD:
            raise NoFillError(f"a {name} position of {qty:g} is below Jupiter's "
                              f"{MIN_COLLATERAL_USD} USD minimum collateral at {lev:g}x")
        if long:
            in_mint, in_dec, coll_token_usd = mint, dec, _dec(price)
        else:
            in_mint, in_dec, coll_token_usd = USDC_MINT, USDC_DECIMALS, Decimal(1)
        collateral_token = collateral_usd / coll_token_usd            # collateral in the input token
        input_amount = int((collateral_token * (Decimal(10) ** in_dec)).to_integral_value(ROUND_DOWN))
        if input_amount <= 0:
            raise NoFillError(f"{qty} of {name} rounds to no collateral")
        self._require_funds(name, in_mint, in_dec, input_amount, long)

        legs = {"sl": stop}
        if target is not None:
            legs["tp"] = target
        slip_bps = max(1, round(max_slippage_pct * 100))
        want = {"asset": name, "side": side_i, "legs": legs, "slippage_bps": slip_bps,
                "collateral_max": input_amount,
                "size_usd_max": int((notional_usd * USD * Decimal("1.02")).to_integral_value(ROUND_DOWN))}
        body = {"asset": name, "inputToken": name if long else "USDC",
                "inputTokenAmount": str(input_amount), "side": side,
                "leverage": f"{lev:g}", "maxSlippageBps": str(slip_bps),
                "walletAddress": self.wallet,
                "tpsl": [{"receiveToken": name if long else "USDC",
                          "triggerPrice": f"{p:g}", "requestType": k}
                         for k, p in (("sl", stop), ("tp", target)) if p is not None]}
        resp = self._api("POST", "positions/increase", body=body)
        serialized = (resp or {}).get("serializedTxBase64")
        if not serialized:
            raise AdapterError(f"Jupiter did not build an order for this {name} entry")
        txid, landed = None, False
        why = ""
        lost = None
        try:
            txid, landed = self._send("entry", serialized, want)
        except Refused as e:
            why = f": {e}"
        except AdapterError as e:
            if not orders.ambiguous(e):
                raise
            lost, landed = e, True     # sent, outcome unknown: the position (with its stop) is the lookup
        try:
            p = self._await_fill(symbol, want_open=True) if landed else self._find(symbol)
        except AdapterError as e:
            if lost is None:
                raise
            raise orders.unknown(f"Jupiter: the {name} entry", lost, e) from lost
        if p is None:
            if lost is not None:       # it may still land: never a NoFillError, which is retried
                raise orders.unknown(f"Jupiter: the {name} entry", lost, "no position yet") from lost
            if landed:
                # the request is on chain and a keeper may still fill it: not "nothing filled",
                # which would send a second request. Unknown, never retried; the engine tracks it.
                raise UnknownOrderError(f"Jupiter: the {name} entry request landed (transaction {txid}) "
                                        f"but no keeper filled it within {FILL_POLLS}s. It may still fill: "
                                        f"it was not sent again", order_id=txid)
            raise NoFillError(f"the {name} entry was not filled by a keeper within {FILL_POLLS}s{why}")
        pos_view = self.position(symbol)
        warnings = ["Jupiter stops are keeper-executed and best-effort, not guaranteed (Jupiter docs)"]
        if lev < float(leverage):
            warnings.append(f"leverage capped at {lev:g}x")
        if margin_mode != "isolated":
            warnings.append("Jupiter perps opened here are isolated")
        sl = next((t for t in p.get("tpslRequests") or [] if str(t.get("requestType")).lower() == "sl"), None)
        if sl is None:
            sl = self._place_stop(symbol, side_i, stop, {"qty": pos_view["qty"], "price": pos_view["entry"],
                                                          "order_id": txid})
        tp = next((t for t in self._find(symbol).get("tpslRequests") or []
                   if str(t.get("requestType")).lower() == "tp"), None)
        if target is not None and tp is None:
            warnings.append("take-profit was not placed on Jupiter; the stop-loss is")
        return {"order_id": txid or "jupiter-entry", "price": pos_view["entry"], "qty": pos_view["qty"],
                "stop_order_id": (sl or {}).get("positionRequestPubkey") or "jupiter-sl",
                "target_order_id": (tp or {}).get("positionRequestPubkey"),
                "warnings": warnings}

    def _require_funds(self, name: str, in_mint: str, in_dec: int, need: int, long: bool) -> None:
        if long and in_mint == WSOL_MINT:
            lamports = (self._rpc("getBalance", [self.wallet, {"commitment": "confirmed"}]) or {}).get("value") or 0
            have = max(0, lamports - int(FEE_RESERVE_SOL * 1e9))
        else:
            acc = ata(self.wallet, in_mint)
            res = self._rpc("getTokenAccountBalance", [acc, {"commitment": "confirmed"}])
            have = int((res or {}).get("value", {}).get("amount") or 0)
        if have < need:
            what = f"{name}" if long else "USDC"
            raise AdapterError(f"the trading wallet does not hold enough {what} for this {name} "
                               f"{'long' if long else 'short'}: it needs {from_base(need, in_dec):g} and "
                               f"has {from_base(have, in_dec):g}. Fund the dedicated wallet with "
                               f"{what} for this side.")

    def _place_stop(self, symbol: str, side_i: int, stop: float, filled: Optional[Dict] = None) -> Dict:
        """The entry should carry its stop. If it did not, place it alone; if that also fails,
        close the position -- it must never stay open unprotected. ``filled`` (qty, price,
        order_id) is what the error carries if that close fails too."""
        name = market_symbol(symbol)
        p = self._find(symbol)
        err = None
        if p is not None:
            want = {"asset": name, "side": side_i, "legs": {"sl": stop}, "slippage_bps": CLOSE_SLIPPAGE_BPS}
            body = {"walletAddress": self.wallet, "positionPubkey": p.get("positionPubkey"),
                    "tpsl": [{"receiveToken": name if side_i == LONG else "USDC",
                              "triggerPrice": f"{stop:g}", "requestType": "sl", "entirePosition": True}]}
            try:
                resp = self._api("POST", "tpsl", body=body)
                if resp.get("requireKeeperSignature"):
                    err = AdapterError("the stop request needs a keeper co-signature, which cannot be "
                                       "signed here")
                elif resp.get("serializedTxBase64"):
                    self._send("stop", resp["serializedTxBase64"], want)
            except AdapterError as e:
                err = e
        wait = err is None or orders.ambiguous(err)   # a lost reply: the stop may still show up
        for i in range(STATE_POLLS if wait else 1):
            now = self._find(symbol)
            legs = (now or {}).get("tpslRequests") or []
            if any(str(t.get("requestType")).lower() == "sl" for t in legs):
                return next(t for t in legs if str(t.get("requestType")).lower() == "sl")
            if i < STATE_POLLS - 1 and wait:
                self._sleep(1.0)
        why = f" ({err})" if err else ""
        try:
            self.close(symbol)
        except Exception as e:  # noqa: BLE001 - never report a close that did not happen
            raise ProtectionError(f"Jupiter did not take the stop-loss{why}, and closing failed ({e}): the "
                                  f"position is OPEN WITHOUT A STOP. Close it on jup.ag",
                                  still_open=filled or {}) from None
        raise ProtectionError(f"Jupiter did not take the stop-loss{why}; the position was closed")

    def cleanup(self, symbol: str) -> int:
        """Cancel this market's resting stop/target trigger requests. Jupiter's cancel may need a
        keeper co-signature; when it does, this cannot sign it, so that leg is left and reported."""
        name = market_symbol(symbol)
        p = self._find(symbol)
        legs = (p or {}).get("tpslRequests") or [] if p else []
        if p is None:                                     # position gone: check any stale legs
            for q in self._positions():
                if str(q.get("asset", "")).upper() == name:
                    legs += q.get("tpslRequests") or []
        n = 0
        for leg in legs:
            pr = leg.get("positionRequestPubkey")
            if not pr:
                continue
            try:
                resp = self._api("DELETE", "tpsl", body={"positionRequestPubkey": pr})
            except AdapterError:
                continue
            if resp.get("requireKeeperSignature") or not resp.get("serializedTxBase64"):
                continue                                  # cannot cancel without a keeper; leave it
            side_i = LONG if str(leg.get("side", "")).lower() == "long" else SHORT
            want = {"asset": name, "side": side_i, "legs": {}, "slippage_bps": CLOSE_SLIPPAGE_BPS}
            try:
                self._send("stop", resp["serializedTxBase64"], want)
                n += 1
            except AdapterError:
                continue
        return n

    def close(self, symbol: str) -> Dict:
        self._verify_custodies()
        name = market_symbol(symbol)
        p = self._find(symbol)
        if p is None:
            return {}   # one read: the engine confirms it gone before anything is cancelled
        long = str(p.get("side", "")).lower() == "long"
        side_i = LONG if long else SHORT
        recv = name if long else "USDC"
        want = {"asset": name, "side": side_i, "legs": {}, "slippage_bps": CLOSE_SLIPPAGE_BPS}
        body = {"positionPubkey": p.get("positionPubkey"), "receiveToken": recv,
                "entirePosition": True, "maxSlippageBps": str(CLOSE_SLIPPAGE_BPS)}
        resp = self._api("POST", "positions/decrease", body=body)
        serialized = (resp or {}).get("serializedTxBase64")
        if not serialized:
            raise AdapterError(f"Jupiter did not build a close for the {name} position")
        txid, landed = self._send("close", serialized, want)
        if not landed:
            raise AdapterError(f"the close of {name} expired before it reached Solana; it is still open")
        if self._await_fill(symbol, want_open=False) is not None:
            raise AdapterError(f"the close of {name} was not filled by a keeper yet; it is still open")
        self.confirm_closed(symbol, lambda: self._find(symbol))
        self.cleanup(symbol)
        mark = self._mark(symbol)
        return {"order_id": txid, "price": mark, "qty": abs(float(p.get("sizeTokenAmount") or 0.0))}

    def _await_fill(self, symbol: str, want_open: bool) -> Optional[Dict]:
        """Wait for the keeper to fill a request: poll until the position appears or disappears."""
        p = None
        for i in range(FILL_POLLS):
            p = self._find(symbol)
            if (p is not None) == want_open:
                return p
            self._sleep(1.0)
        return p
