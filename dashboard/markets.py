"""What a market actually is, instead of a string that looks like a crypto pair.

Everywhere else a market is still its ``symbol`` - ``BTCUSDT``, ``AAPL`` - because that is
the key in active.json, in a signal, in a position. A ``Market`` is the *facts about* that
symbol, asked of whoever knows them: the adapter you trade on, or the source the candles
come from. Nothing is invented here; when nobody knows, the fields stay None and callers
must cope rather than guess.

    BTCUSDT  -> base BTC,  quote USDT, kind perp,  lot 0.001,  min_notional 5
    AAPL     -> base AAPL, quote USD,  kind stock, lot 1,      min_notional 0.35

``kind`` is what decides behaviour that is not universal: leverage and margin mode mean
nothing on a stock or a spot balance, a ``future`` expires, and a ``stock`` only trades
while its exchange is open (which is where trading sessions will hang).
"""
import re
from dataclasses import asdict, dataclass
from typing import Dict, Optional

KINDS = ("spot", "perp", "future", "stock", "fx", "commodity", "index", "unknown")

#: Quote currencies a symbol may end with, longest first so USDT beats USD.
QUOTES = ("USDT", "USDC", "BUSD", "TUSD", "FDUSD", "USD", "EUR", "GBP", "JPY", "BTC", "ETH", "BNB")

#: Leverage and margin mode only exist on these.
MARGINED = ("perp", "future")

# ---------------------------------------------------------------- asset class (offline)
#
# What *kind of thing* a bare market symbol is, decided from the repo's own tables with no
# network. This is how a caller (for example SEC EDGAR) tells a US stock apart from a crypto
# pair, a commodity or an FX pair without a hand-made denylist that misses names. The tables
# mirror the data providers (commodity aliases and FX codes follow providers/yahoo.py; the ETFs
# are the ones bundled under dashboard/universes).

#: Friendly commodity names (not a company), same set providers/yahoo.py maps to =F tickers.
_COMMODITY_ALIASES = {"GOLD", "XAU", "SILVER", "XAG", "OIL", "WTI", "CRUDE", "WTIOIL", "BRENT", "BRENTOIL",
                      "NATGAS", "GAS", "COPPER"}
#: ISO currency codes that form an FX pair.
_FX_CODES = {"USD", "EUR", "JPY", "GBP", "AUD", "NZD", "CAD", "CHF", "CNY", "HKD",
             "SEK", "NOK", "MXN", "SGD", "ZAR"}
#: Quote tokens that mark a crypto pair (fiat quotes such as USD/EUR are left out on purpose).
_CRYPTO_QUOTES = ("USDT", "USDC", "BUSD", "TUSD", "FDUSD", "BTC", "ETH", "BNB")
#: Well-known bare crypto bases, so ``BTC`` or ``NEAR`` (no quote) is not mistaken for a US ticker.
#: This only refines the ambiguous bare-token case; pairs, commodities, FX, indices and ETFs are
#: already placed above without it.
_CRYPTO_BASES = {"BTC", "ETH", "BNB", "XRP", "ADA", "SOL", "DOGE", "LTC", "LINK", "DOT", "AVAX",
                 "TRX", "NEAR", "SUI", "APT", "ARB", "OP", "MATIC", "ATOM", "UNI", "AAVE", "FIL",
                 "ICP", "XLM", "ALGO", "TON", "PEPE", "WIF", "BONK", "SHIB"}
#: Common US ETFs, from the bundled universes. An ETF does not file company reports on EDGAR.
_US_ETFS = {"SPY", "QQQ", "IWM", "EFA", "EEM", "TLT", "IEF", "LQD", "HYG", "GLD", "SLV", "DBC",
            "VNQ", "XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY"}
#: What a plain US stock ticker looks like: one to five letters, with an optional class suffix.
_TICKER_RE = re.compile(r"[A-Z]{1,5}(?:\.[A-Z])?")

#: The asset classes :func:`asset_class` returns.
ASSET_CLASSES = ("crypto", "commodity", "fx", "index", "etf", "us_equity", "unknown")


def asset_class(symbol: str) -> str:
    """A best-effort asset class for a market symbol, from the repo's own tables and no network:
    one of :data:`ASSET_CLASSES`. A caller uses it to decide which symbols it even makes sense to
    look up on SEC EDGAR (only ``us_equity``, or an exact ticker typed on the CLI). It never
    guesses a company by a similar name: anything it cannot place is ``unknown``."""
    s = str(symbol or "").strip().upper()
    if not s:
        return "unknown"
    if s.startswith("^") or "=" in s:          # Yahoo-style index/notation (^GSPC, GC=F)
        return "index"
    if s in _COMMODITY_ALIASES:
        return "commodity"
    for q in _CRYPTO_QUOTES:                    # a crypto pair: alpha base + a crypto quote
        if s.endswith(q) and len(s) > len(q) and s[: -len(q)].isalpha():
            return "crypto"
    base = s[:-3] if (s.endswith("USD") and len(s) > 3) else s   # look past a plain USD quote
    if base in _COMMODITY_ALIASES:              # XAUUSD -> commodity
        return "commodity"
    if base in _CRYPTO_BASES:                   # a bare crypto major (BTC, NEAR), or SOLUSD
        return "crypto"
    if len(s) == 6 and s[:3] in _FX_CODES and s[3:] in _FX_CODES:
        return "fx"
    if base in _US_ETFS or s in _US_ETFS:
        return "etf"
    if _TICKER_RE.fullmatch(base):
        return "us_equity"
    return "unknown"


def equity_ticker(symbol: str) -> Optional[str]:
    """The bare US-stock ticker to look up for ``symbol`` when it is a stock, else None. Strips a
    trailing fiat quote a perp-style symbol may carry (``AAPLUSD`` -> ``AAPL``)."""
    s = str(symbol or "").strip().upper()
    if asset_class(s) != "us_equity":
        return None
    for q in ("USDT", "USDC", "USD"):
        if s.endswith(q) and len(s) > len(q):
            return s[: -len(q)]
    return s


@dataclass(frozen=True)
class Market:
    symbol: str                        # the key used everywhere else
    base: str
    quote: Optional[str] = None
    kind: str = "unknown"
    venue: Optional[str] = None        # who told us: an adapter or a data source
    tick: Optional[float] = None       # smallest price step
    lot: Optional[float] = None        # smallest size step, in base units
    min_notional: Optional[float] = None   # smallest order, in quote currency
    max_leverage: Optional[float] = None
    expires_at: Optional[int] = None   # unix seconds, for a dated future

    @property
    def margined(self) -> bool:
        return self.kind in MARGINED

    def as_dict(self) -> Dict:
        return asdict(self)


def parse(symbol: str, venue: Optional[str] = None) -> Market:
    """A last resort when no venue can describe the symbol: split off a known quote.

    This is a guess and says so by leaving ``kind`` unknown. Prefer ``resolve``.
    """
    s = symbol.upper().strip()
    for q in QUOTES:
        if len(s) > len(q) and s.endswith(q):
            return Market(symbol=s, base=s[: -len(q)], quote=q, venue=venue)
    return Market(symbol=s, base=s, venue=venue)


def resolve(symbol: str, teller=None, venue: Optional[str] = None) -> Market:
    """Ask ``teller`` (an adapter, or anything with ``market(symbol)``) what this is.

    Falls back to ``parse`` when there is no teller, when it does not implement
    ``market()``, or when it cannot answer - a market the engine cannot describe is still
    tradable, it just has fewer guarantees.
    """
    if teller is not None and hasattr(teller, "market"):
        try:
            m = teller.market(symbol)
            if isinstance(m, Market):
                return m
            if isinstance(m, dict):
                return from_dict(symbol, m, venue)
        except Exception:  # noqa: BLE001 - describing a market must never stop a trade
            pass
    return parse(symbol, venue)


def from_dict(symbol: str, d: Dict, venue: Optional[str] = None) -> Market:
    """Build a Market from an adapter's own vocabulary, keeping only what it actually said."""
    guess = parse(symbol, venue)
    kind = str(d.get("kind") or guess.kind).lower()
    return Market(
        symbol=symbol.upper(),
        base=str(d.get("base") or guess.base).upper(),
        quote=(str(d["quote"]).upper() if d.get("quote") else guess.quote),
        kind=kind if kind in KINDS else "unknown",
        venue=venue or d.get("venue"),
        tick=_f(d.get("tick")),
        lot=_f(d.get("lot")),
        min_notional=_f(d.get("min_notional")),
        max_leverage=_f(d.get("max_leverage")),
        expires_at=int(d["expires_at"]) if d.get("expires_at") else None,
    )


def _f(v) -> Optional[float]:
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None
