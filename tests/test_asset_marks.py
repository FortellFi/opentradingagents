"""Asset marks: the small round logo shown beside a market ticker (static/assetmark.js).

Three things must stay in step, or the page shows a wrong or missing mark: the files in
static/assets/<class>/, the manifest that lists them by class (static/assets/manifest.js), and
the SOURCES.md table that records where each came from. These check all three agree, that every
file is small and carries nothing active (a logo file must never be able to run script), and
that the shipped manifest is well formed. A node check then renders assetMark itself: the right
file for the right class, a neutral mark when the class is unknown or no file is listed, and no
request for a file that is not there.

The ai/ folder under static/assets/ holds agent logos owned by another part of the app; it is
left out of these checks on purpose.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "dashboard" / "static" / "assets"
MANIFEST = ASSETS / "manifest.js"
SOURCES = ASSETS / "SOURCES.md"
AMARK = ROOT / "dashboard" / "static" / "assetmark.js"

CLASSES = ("crypto", "stock", "fund", "commodity", "currency")
# Things a logo file must never contain: a script, an event handler, a foreignObject (which can
# hold HTML), a link out (which could phone home or pull in script), or an entity declaration.
BANNED = (r"<script", r"\son\w+\s*=", r"<foreignObject", r"javascript:",
          r"href\s*=\s*['\"]?https?:", r"xlink:href\s*=\s*['\"]?https?:", r"<!ENTITY")


def _object_after(name, text):
    """The strict-JSON object written after `const <name> =` in manifest.js."""
    blob = text.split(name + " =", 1)[1]
    depth, start = 0, blob.index("{")
    for i in range(start, len(blob)):
        if blob[i] == "{":
            depth += 1
        elif blob[i] == "}":
            depth -= 1
            if depth == 0:
                return json.loads(blob[start:i + 1])
    raise AssertionError("no object found for " + name)


def _manifest():
    return _object_after("ASSET_MARKS", MANIFEST.read_text())


def _plate():
    return _object_after("ASSET_PLATE", MANIFEST.read_text())


def _sources_files():
    out = []
    for line in SOURCES.read_text().splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        head = [c.strip() for c in line.strip("|").split("|")][0].strip("`").strip()
        if head in ("File", "") or set(head) <= {"-"}:
            continue
        out.append(head)
    return out


def _disk_files():
    """Every mark file on disk as "<class>/<name>", for the five classes only (not ai/)."""
    out = []
    for cls in CLASSES:
        d = ASSETS / cls
        if d.is_dir():
            out += [f"{cls}/{p.name}" for p in d.iterdir()
                    if p.is_file() and p.suffix.lower() in (".svg", ".png")]
    return sorted(out)


def test_the_manifest_is_well_formed():
    m = _manifest()
    assert set(m) == set(CLASSES), "the manifest keys are exactly the five classes"
    for cls, group in m.items():
        assert isinstance(group, dict), cls
        for key, fname in group.items():
            assert key == key.upper(), f"{cls} key {key!r} is not upper-case"
            assert isinstance(fname, str) and fname, f"{cls}/{key} has no file name"
            assert "/" not in fname, f"{cls}/{key} file name holds a path"
            assert Path(fname).suffix.lower() in (".svg", ".png"), fname


def test_files_manifest_and_sources_all_agree():
    disk = set(_disk_files())
    listed = {f"{cls}/{f}" for cls, group in _manifest().items() for f in group.values()}
    sources = set(_sources_files())
    assert listed <= disk, f"manifest names files that are not on disk: {listed - disk}"
    assert disk <= listed, f"files on disk are not in the manifest: {disk - listed}"
    assert disk <= sources, f"files on disk are not in SOURCES.md: {disk - sources}"
    assert sources <= disk, f"SOURCES.md names files that are not on disk: {sources - disk}"


def test_every_file_is_small_and_carries_nothing_active():
    checked = 0
    for cls in CLASSES:
        for p in sorted((ASSETS / cls).glob("*")):
            if not (p.is_file() and p.suffix.lower() in (".svg", ".png")):
                continue
            checked += 1
            cap = 8 * 1024 if p.suffix.lower() == ".svg" else 12 * 1024
            assert p.stat().st_size <= cap, f"{cls}/{p.name} is {p.stat().st_size} bytes (cap {cap})"
            if p.suffix.lower() == ".svg":
                text = p.read_text(errors="replace")
                for pat in BANNED:
                    assert not re.search(pat, text, re.I), f"{cls}/{p.name} contains {pat!r}"
    assert checked, "no asset files were checked"


def test_plate_list_names_only_tickers_that_exist():
    m, plate = _manifest(), _plate()
    assert set(plate) <= set(CLASSES)
    for cls, keys in plate.items():
        for k in keys:
            assert k in m[cls], f"plate lists {cls}/{k}, which the manifest does not have"


# --- assetMark itself, rendered in node with a stand-in manifest -----------------------------

_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")

HEAD = r"""
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => (
  {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const ASSET_MARKS = {
  crypto: {BTC: "BTC.svg", PEPE: "PEPE.png", KAVA: "KAVA.svg", NET: "NET.svg", SOL: "SOL.svg"},
  stock: {AAPL: "AAPL.svg", META: "META.png", NET: "NET.png", INTC: "INTC.svg"},
  fund: {SPY: "SPY.svg"},
  commodity: {GOLD: "GOLD.svg"},
  currency: {EUR: "EUR.svg"}
};
const ASSET_PLATE = {crypto: [], stock: ["AAPL"], fund: [], commodity: [], currency: []};
"""

RUN = r"""
const img = h => (h.match(/src="([^"]*)"/) || [,null])[1];
const out = {
  cryptoPair: img(assetMark("BTCUSDT")),
  ccxt: img(assetMark("BTC/USDT:USDT")),
  dashPerp: img(assetMark("BTC-PERP")),
  bareStock: img(assetMark("AAPL")),
  bareStockNet: img(assetMark("NET")),
  stockWithClass: img(assetMark("AAPL", {cls: "stocks"})),
  usEquity: img(assetMark("AAPL", {cls: "us_equity"})),
  wrongClass: img(assetMark("META", {cls: "crypto"})),
  rightClass: img(assetMark("META", {cls: "stocks"})),
  cryptoNetNeedsClass: img(assetMark("NET", {cls: "crypto"})),
  multiplierLower: img(assetMark("kPEPE", {cls: "crypto"})),
  multiplier1000: img(assetMark("1000PEPE", {cls: "crypto"})),
  exactBeatsStrip: img(assetMark("KAVA", {cls: "crypto"})),
  knetStock: img(assetMark("KNET", {cls: "stock"})),
  knetCrypto: img(assetMark("KNET", {cls: "crypto"})),
  kPepeStock: img(assetMark("kPEPE", {cls: "stock"})),
  commodity: img(assetMark("GOLD")),
  fx: img(assetMark("EURUSD")),
  index: img(assetMark("^GSPC")),
  fundWithClass: img(assetMark("SPY", {cls: "etfs"})),
  neutralHasBox: assetMark("ZZZZZ").includes('class="amark"') && assetMark("ZZZZZ").includes("--am:16px"),
  cardSize: assetMark("BTCUSDT", {size: 20}).includes("--am:20px"),
  letters: (assetMark("WBTC").match(/amark-txt">([^<]*)</) || [,""])[1],
  noImgWhenUnlisted: /<img/.test(assetMark("DOGEUSDT")),
  plate: assetMark("AAPL", {cls: "stocks"}).includes("amark-plate"),
  noPlate: assetMark("META", {cls: "stocks"}).includes("amark-plate"),
  keyWBTC: tickerKey("WBTC"),
  keySTETH: tickerKey("STETH"),
  keyCBETH: tickerKey("CBETH"),
  keySOLBTC: tickerKey("SOLBTC"),
  keyWBTCUSDT: tickerKey("WBTCUSDT"),
  keyBTCUSDT: tickerKey("BTCUSDT"),
  keyETHBTC: tickerKey("ETHBTC"),
};
console.log(JSON.stringify(out));
process.exit(0);
"""


@_node
def test_assetmark_renders_the_right_mark():
    src = re.sub(r"^import .*?;\n", "", AMARK.read_text(), flags=re.S | re.M)
    src = re.sub(r"^export ", "", src, flags=re.M)
    res = subprocess.run(["node", "--input-type=module", "-e", HEAD + src + RUN],
                         capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr[-2000:]
    o = json.loads(res.stdout.strip().splitlines()[-1])
    assert o["cryptoPair"] == "/static/assets/crypto/BTC.svg"
    assert o["ccxt"] == "/static/assets/crypto/BTC.svg"
    assert o["dashPerp"] == "/static/assets/crypto/BTC.svg"
    # A bare 1-to-5-letter ticker that is no coin/commodity/ETF/FX is a US stock (markets.py),
    # so it shows its stock logo with no class passed. This is the user's main case.
    assert o["bareStock"] == "/static/assets/stock/AAPL.svg"
    assert o["bareStockNet"] == "/static/assets/stock/NET.png", "bare NET is the stock, not the coin"
    assert o["stockWithClass"] == "/static/assets/stock/AAPL.svg"
    assert o["usEquity"] == "/static/assets/stock/AAPL.svg"
    assert o["wrongClass"] is None, "a wrong class shows no logo, never the wrong one"
    assert o["rightClass"] == "/static/assets/stock/META.png"
    assert o["cryptoNetNeedsClass"] == "/static/assets/crypto/NET.svg", "the coin NET only with cls crypto"
    assert o["multiplierLower"] == "/static/assets/crypto/PEPE.png"
    assert o["multiplier1000"] == "/static/assets/crypto/PEPE.png"
    assert o["exactBeatsStrip"] == "/static/assets/crypto/KAVA.svg"
    # The K prefix is stripped only for class crypto and a known multiplier base, so a stock KNET
    # never shows the coin NET's logo, and KNET as a coin is not a known multiplier so it stays whole.
    assert o["knetStock"] is None, "KNET is a stock: never the coin NET"
    assert o["knetCrypto"] is None, "KNET is not a known k-multiplier coin: no NET"
    assert o["kPepeStock"] is None, "a stock kPEPE does not de-prefix to PEPE"
    assert o["commodity"] == "/static/assets/commodity/GOLD.svg"
    assert o["fx"] == "/static/assets/currency/EUR.svg"
    assert o["index"] is None
    assert o["fundWithClass"] == "/static/assets/fund/SPY.svg"
    assert o["neutralHasBox"] is True, "always a fixed-size box, so no layout jump"
    assert o["cardSize"] is True
    assert o["letters"] == "WB", "WBTC keeps its own letters: not cut to a BTC pair"
    assert o["noImgWhenUnlisted"] is False, "no <img> for a file that is not listed (no 404)"
    assert o["plate"] is True
    assert o["noPlate"] is False
    # A coin quote (BTC/ETH/BNB) comes off only when the remainder is itself a known coin, so a
    # wrapped or staked token keeps its whole name and is not cut to the quote's leftovers.
    assert o["keyWBTC"] == "WBTC"
    assert o["keySTETH"] == "STETH"
    assert o["keyCBETH"] == "CBETH"
    assert o["keySOLBTC"] == "SOL", "SOL quoted in BTC: SOL is a known coin, so the key is SOL"
    assert o["keyWBTCUSDT"] == "WBTC", "the USDT quote comes off, then WBTC stays whole"
    assert o["keyBTCUSDT"] == "BTC"
    assert o["keyETHBTC"] == "ETH", "ETH quoted in BTC: ETH is a known coin"


# A spread of symbols: bare stocks (some that collide with coin names), coins, pairs, ETFs,
# commodities, FX, indices and odd shapes, so the parity below is a real test and not a formality.
PARITY_SYMBOLS = [
    "AAPL", "INTC", "NBIS", "MSTR", "NVDA", "TSLA", "AMD", "ARM", "AVGO", "BAC", "JPM", "CSCO",
    "META", "COIN", "ANT", "NET", "LIT", "MET", "KNET", "ABCDE", "ABCDEF", "AAPL.A",
    "BTC", "ETH", "SOL", "NEAR", "PEPE", "SHIB", "DOGE", "WIF", "BONK", "XRP", "ADA", "TON",
    "BTCUSDT", "ETHUSDC", "SOLUSD", "DOGEUSDT", "WBTC", "STETH", "SOLBTC", "ETHBTC", "BTCETH",
    "1000PEPE", "KPEPE", "KAVA", "KNC",
    "GOLD", "XAU", "SILVER", "OIL", "NATGAS", "XAUUSD",
    "EURUSD", "GBPUSD", "USDJPY", "AUDCAD",
    "SPY", "QQQ", "GLD", "XLK", "XLF",
    "^GSPC", "GC=F", "", "A", "ZZZZZ",
]


@_node
def test_js_asset_class_matches_the_python_app():
    """assetClass() in assetmark.js must agree with markets.asset_class() in the app, symbol for
    symbol, so the dashboard places a bare ticker the same way the app does: a bare stock as a US
    stock (its logo shows), a coin as crypto, and so on."""
    from dashboard import markets
    want = {s: markets.asset_class(s) for s in PARITY_SYMBOLS}
    src = re.sub(r"^import .*?;\n", "", AMARK.read_text(), flags=re.S | re.M)
    src = re.sub(r"^export ", "", src, flags=re.M)
    run = ("const SYMS = " + json.dumps(PARITY_SYMBOLS) + ";\n"
           "const got = {}; for (const s of SYMS) got[s] = assetClass(s);\n"
           "console.log(JSON.stringify(got)); process.exit(0);\n")
    res = subprocess.run(["node", "--input-type=module", "-e", HEAD + src + run],
                         capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr[-2000:]
    got = json.loads(res.stdout.strip().splitlines()[-1])
    disagree = {s: (want[s], got.get(s)) for s in PARITY_SYMBOLS if want[s] != got.get(s)}
    assert not disagree, f"JS assetClass disagrees with Python asset_class: {disagree}"
