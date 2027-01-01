// A small round mark shown beside a market ticker everywhere the dashboard names one. When a
// logo file for that ticker and asset class is on hand it shows; otherwise a calm neutral mark
// with the first letter or two. A wrong logo is worse than none, so a logo shows only when the
// class is known or certain and a file for that exact class and ticker is listed in the manifest.
//
// The mark is a fixed size (so a row never grows taller) and the logo is an <img>, never inline
// SVG, so a logo file can never run script. The <img> loads lazily, decodes async, and removes
// itself if it fails, leaving the neutral mark. The manifest is a static import, so the page asks
// only for files that exist (no 404 probing).
import { esc } from "./util.js";
import { ASSET_MARKS, ASSET_PLATE } from "./assets/manifest.js";

// The five classes a mark can belong to. Index, unknown and anything else get no logo.
export const MARK_CLASSES = ["crypto", "stock", "fund", "commodity", "currency"];

// Every class word the app uses, from markets.py (asset_class), the screener and venue kinds,
// mapped onto one of the five manifest classes, or left out when it is not one we mark.
const CLASS_ALIAS = {
  crypto: "crypto", coin: "crypto",
  stock: "stock", stocks: "stock", us_equity: "stock", equity: "stock",
  fund: "fund", funds: "fund", etf: "fund", etfs: "fund",
  commodity: "commodity", commodities: "commodity",
  currency: "currency", fx: "currency", forex: "currency",
  // index, unknown, "" -> no mark
};

// One of the five manifest classes for any class word the app passes, or null.
export function normClass(cls) {
  if (!cls) return null;
  return CLASS_ALIAS[String(cls).trim().toLowerCase()] || null;
}

// Crypto quote tokens that mark a pair as crypto (fiat quotes are left out on purpose, so AAPLUSD
// stays a stock). Mirrors markets.py _CRYPTO_QUOTES, same order.
const CRYPTO_QUOTES = ["USDT", "USDC", "BUSD", "TUSD", "FDUSD", "BTC", "ETH", "BNB"];
// The stablecoin quotes among them: a concatenated pair with one of these always keys by its base
// (BTCUSDT -> BTC). The three coin quotes (BTC, ETH, BNB) are handled with more care below.
const STABLE_QUOTES = ["USDT", "USDC", "BUSD", "TUSD", "FDUSD"];
// Friendly commodity names, mirroring markets.py _COMMODITY_ALIASES.
const COMMODITY_ALIASES = new Set(["GOLD", "XAU", "SILVER", "XAG", "OIL", "WTI", "CRUDE",
  "WTIOIL", "BRENT", "BRENTOIL", "NATGAS", "GAS", "COPPER"]);
// ISO currency codes that form a 6-letter FX pair, mirroring markets.py _FX_CODES.
const FX_CODES = new Set(["USD", "EUR", "JPY", "GBP", "AUD", "NZD", "CAD", "CHF", "CNY", "HKD",
  "SEK", "NOK", "MXN", "SGD", "ZAR"]);
// Well-known bare crypto bases, mirroring markets.py _CRYPTO_BASES, so a bare or dashed major
// (BTC, ETH, BTC-PERP) is certainly a coin and not mistaken for a stock ticker.
const CRYPTO_BASES = new Set(["BTC", "ETH", "BNB", "XRP", "ADA", "SOL", "DOGE", "LTC", "LINK",
  "DOT", "AVAX", "TRX", "NEAR", "SUI", "APT", "ARB", "OP", "MATIC", "ATOM", "UNI", "AAVE", "FIL",
  "ICP", "XLM", "ALGO", "TON", "PEPE", "WIF", "BONK", "SHIB"]);
// Common US ETFs, mirroring markets.py _US_ETFS (a fund, not a company stock).
const US_ETFS = new Set(["SPY", "QQQ", "IWM", "EFA", "EEM", "TLT", "IEF", "LQD", "HYG", "GLD",
  "SLV", "DBC", "VNQ", "XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY"]);
// What a plain US stock ticker looks like, mirroring markets.py _TICKER_RE: one to five letters
// with an optional class suffix. Anchored so it matches the whole token (Python fullmatch).
const TICKER_RE = /^[A-Z]{1,5}(\.[A-Z])?$/;
// Coins that carry a size-multiplier prefix (kPEPE, 1000PEPE) on some venues. The de-prefixed
// name is tried only for these, and only for class crypto, so a stock such as KNET is never cut
// to NET and a coin such as KAVA is never cut to AVA.
const MULTIPLIER_BASES = new Set(["PEPE", "SHIB", "BONK", "FLOKI", "X"]);

// The asset class of a symbol from its own shape, an exact port of markets.py asset_class so the
// dashboard and the app agree on what a bare ticker is. Returns one of markets.ASSET_CLASSES:
// crypto, commodity, fx, index, etf, us_equity or unknown. Exported so a test can check it
// matches the Python function symbol for symbol.
export function assetClass(symbol) {
  const s = String(symbol == null ? "" : symbol).trim().toUpperCase();
  if (!s) return "unknown";
  if (s.startsWith("^") || s.includes("=")) return "index";       // ^GSPC, GC=F
  if (COMMODITY_ALIASES.has(s)) return "commodity";
  for (const q of CRYPTO_QUOTES) {                                 // base (letters only) + quote
    if (s.endsWith(q) && s.length > q.length && /^[A-Z]+$/.test(s.slice(0, -q.length))) return "crypto";
  }
  const base = (s.endsWith("USD") && s.length > 3) ? s.slice(0, -3) : s;   // past a plain USD quote
  if (COMMODITY_ALIASES.has(base)) return "commodity";
  if (CRYPTO_BASES.has(base)) return "crypto";
  if (s.length === 6 && FX_CODES.has(s.slice(0, 3)) && FX_CODES.has(s.slice(3))) return "fx";
  if (US_ETFS.has(base) || US_ETFS.has(s)) return "etf";
  if (TICKER_RE.test(base)) return "us_equity";
  return "unknown";
}

// Reduce a symbol in any form the app uses to the plain form markets.asset_class expects, so the
// class rules apply the same way to a ccxt or venue-prefixed market:
//   BTC/USDT:USDT -> BTCUSDT   xyz:AAPL -> AAPL   BTC-PERP -> BTC   ETH-USD -> ETHUSD
function plainForm(symbol) {
  let s = String(symbol == null ? "" : symbol).trim();
  if (!s) return "";
  if (s.includes("/")) {                                   // ccxt base/quote[:settle]
    const parts = s.split("/");
    s = parts[0] + (parts[1] ? parts[1].split(":")[0] : "");
  } else if (s.includes(":")) {
    s = s.split(":").pop();                                // a venue prefix like xyz:AAPL
  }
  s = s.replace(/-(PERP|SWAP)$/i, "");                     // a dashed perp suffix carries no quote
  s = s.replace(/-/g, "");                                 // ETH-USD -> ETHUSD
  return s.toUpperCase();
}

// The bare ticker key for a symbol in any form the app uses, upper-cased:
//   BTCUSDT, SOLUSDC        -> BTC, SOL   (a concatenated crypto pair, stable quote)
//   BTC/USDT:USDT           -> BTC        (ccxt)
//   BTC-PERP, ETH-USD       -> BTC, ETH   (a dashed perp / pair)
//   SOLBTC                  -> SOL        (a coin quoted in a coin: cut only when the rest is a coin)
//   WBTC, STETH             -> WBTC, STETH (left whole: W and ST are not coins)
//   xyz:AAPL                -> AAPL       (a venue-prefixed market)
//   EURUSD                  -> EUR        (an FX pair keys by its base)
//   kPEPE, 1000PEPE         -> KPEPE, 1000PEPE (the prefix is handled per class in candidates)
//   AAPL, GOLD, ^GSPC       -> AAPL, GOLD, ^GSPC
export function tickerKey(symbol) {
  let s = plainForm(symbol);
  if (!s) return "";
  for (const q of STABLE_QUOTES) {                          // a stablecoin quote always comes off
    if (s.length > q.length && s.endsWith(q) && /^[A-Z0-9]+$/.test(s.slice(0, -q.length))) {
      s = s.slice(0, -q.length);
      break;
    }
  }
  if (s.length > 3 && s.endsWith("USD") && /^[A-Z0-9]+$/.test(s.slice(0, -3))) {
    s = s.slice(0, -3);                                     // a plain USD quote comes off too
  }
  for (const q of ["BTC", "ETH", "BNB"]) {                  // a coin quote: only if the rest is a coin
    if (s.length > q.length && s.endsWith(q)) {
      const rem = s.slice(0, -q.length);
      const known = CRYPTO_BASES.has(rem) || (ASSET_MARKS.crypto && !!ASSET_MARKS.crypto[rem]);
      if (/^[A-Z0-9]+$/.test(rem) && known) { s = rem; break; }
    }
  }
  if (s.length === 6 && FX_CODES.has(s.slice(0, 3)) && FX_CODES.has(s.slice(3))) {
    s = s.slice(0, 3);                                      // an FX pair keys by its base (EUR)
  }
  return s;
}

// The candidate keys to try in the manifest for a class, most exact first. A size-multiplier
// prefix (k or 1000) gives a second candidate only for class crypto and only for a known base
// (kPEPE, 1000PEPE -> PEPE), so a stock KNET never matches NET and a coin KAVA never matches AVA.
function candidates(key, klass) {
  const out = [key];
  if (klass === "crypto") {
    let stripped = null;
    if (key.startsWith("1000") && key.length > 4) stripped = key.slice(4);
    else if (key.startsWith("K") && key.length > 1) stripped = key.slice(1);
    if (stripped && MULTIPLIER_BASES.has(stripped)) out.push(stripped);
  }
  return out;
}

// The asset class of a symbol when the caller did not say, following markets.asset_class exactly
// (so a bare 1-to-5-letter ticker that is no known coin, commodity, ETF or FX is a US stock, and
// gets its logo everywhere) and mapped onto one of the five manifest classes, or null for an
// index or an unplaceable token. A class the caller passes always wins over this.
function certainClass(symbol) {
  return CLASS_ALIAS[assetClass(plainForm(symbol))] || null;
}

// The manifest key (ticker) matched for a class, or null. The manifest keys by class, so a
// ticker that is both a coin and a stock (META, COIN) only matches when the class matches. The
// files live in static/assets/<class>/, so the matched key plus the class give the path.
function markKey(klass, key) {
  const group = klass && ASSET_MARKS[klass];
  if (!group) return null;
  for (const k of candidates(key, klass)) {
    if (Object.prototype.hasOwnProperty.call(group, k) && group[k]) return k;
  }
  return null;
}

// Whether a matched mark needs a white round plate behind it (a black or thin mark would vanish
// on the dark theme otherwise). Listed per class in the manifest.
function needsPlate(klass, matched) {
  const list = klass && ASSET_PLATE && ASSET_PLATE[klass];
  return !!(list && list.indexOf(matched) !== -1);
}

// The first letter or two of a ticker, for the neutral fallback mark.
function letters(key) {
  const a = key.replace(/[^A-Z0-9]/gi, "").slice(0, 2).toUpperCase();
  return a || "?";
}

// A small round mark for a market ticker. Options:
//   size: the box in px (16 in compact places, 20 on cards; default 16)
//   cls:  the asset class if the caller knows it (crypto, stock, fund, commodity, currency, or
//         the app's own words us_equity/etfs/stocks/commodities/fx). When absent it is inferred
//         only if certain from the symbol's shape.
// Always returns a fixed-size span, so it never causes a layout jump and never throws.
export function assetMark(symbol, opts = {}) {
  const size = opts.size || 16;
  const key = tickerKey(symbol);
  const klass = normClass(opts.cls) || certainClass(symbol);
  const matched = key ? markKey(klass, key) : null;
  const group = matched && ASSET_MARKS[klass];
  const file = matched ? group[matched] : null;
  const style = `--am:${Number(size) || 16}px`;
  const plate = matched && needsPlate(klass, matched) ? " amark-plate" : "";
  const img = file
    ? `<img class="amark-img" src="/static/assets/${esc(klass)}/${esc(file)}" alt="" aria-hidden="true" loading="lazy" decoding="async" onerror="this.remove()">`
    : "";
  return `<span class="amark${plate}" style="${style}" aria-hidden="true"><span class="amark-txt">${esc(letters(key))}</span>${img}</span>`;
}
