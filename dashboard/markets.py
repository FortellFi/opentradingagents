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
from dataclasses import asdict, dataclass
from typing import Dict, Optional

KINDS = ("spot", "perp", "future", "stock", "fx", "commodity", "index", "unknown")

#: Quote currencies a symbol may end with, longest first so USDT beats USD.
QUOTES = ("USDT", "USDC", "BUSD", "TUSD", "FDUSD", "USD", "EUR", "GBP", "JPY", "BTC", "ETH", "BNB")

#: Leverage and margin mode only exist on these.
MARGINED = ("perp", "future")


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
