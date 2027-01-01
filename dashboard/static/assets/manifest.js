// Asset marks, keyed by asset class. Each value maps a bare upper-case TICKER to its file name
// in static/assets/<class>/ (an .svg or .png). The page (assetmark.js) imports this map and shows
// a logo beside a ticker only when the market's class matches one of these and the key is listed.
//
// A ticker that is both a coin and a stock (META, COIN, ANT) lives under each class it belongs to,
// so the right mark shows only when the class matches; ANT here is Anthropic (the stock), not the
// coin. Keep this map, the files on disk and SOURCES.md in step: a test (tests/test_asset_marks.py)
// fails if any one of the three names a file the others do not.
//
// ASSET_PLATE lists, per class, the tickers whose mark is black or thin and needs a white round
// plate behind it so it does not vanish on the dark theme.
//
// The two objects below each "=" are strict JSON so the test can read them without a JS engine.
export const ASSET_MARKS =
{
  "crypto": {"AAVE": "AAVE.svg", "ADA": "ADA.svg", "ARB": "ARB.svg", "AVAX": "AVAX.svg", "BNB": "BNB.svg", "BTC": "BTC.svg", "CHIP": "CHIP.svg", "CRV": "CRV.svg", "DOGE": "DOGE.svg", "ENA": "ENA.svg", "ETH": "ETH.svg", "FET": "FET.svg", "FIL": "FIL.svg", "HYPE": "HYPE.svg", "JTO": "JTO.svg", "JUP": "JUP.svg", "LINK": "LINK.svg", "LIT": "LIT.svg", "LTC": "LTC.svg", "MEGA": "MEGA.svg", "MET": "MET.svg", "MON": "MON.svg", "MORPHO": "MORPHO.svg", "NEAR": "NEAR.svg", "NMR": "NMR.svg", "ONDO": "ONDO.svg", "PEPE": "PEPE.png", "SHIB": "SHIB.svg", "SOL": "SOL.svg", "VVV": "VVV.svg", "WLD": "WLD.svg", "XRP": "XRP.svg", "ZEC": "ZEC.svg"},
  "stock": {"AAPL": "AAPL.svg", "AMAT": "AMAT.svg", "AMD": "AMD.svg", "AMZN": "AMZN.svg", "ANT": "ANT.svg", "ARM": "ARM.svg", "ASML": "ASML.svg", "AVGO": "AVGO.svg", "BABA": "BABA.svg", "BAC": "BAC.svg", "CBRS": "CBRS.png", "COIN": "COIN.svg", "CRCL": "CRCL.svg", "CRWD": "CRWD.svg", "CRWV": "CRWV.svg", "CSCO": "CSCO.svg", "DELL": "DELL.svg", "GOOGL": "GOOGL.png", "HOOD": "HOOD.svg", "IBM": "IBM.svg", "INTC": "INTC.svg", "IREN": "IREN.svg", "JPM": "JPM.svg", "LLY": "LLY.svg", "META": "META.svg", "MRVL": "MRVL.svg", "MSFT": "MSFT.svg", "MSTR": "MSTR.svg", "MU": "MU.svg", "NBIS": "NBIS.svg", "NET": "NET.svg", "NFLX": "NFLX.svg", "NVDA": "NVDA.svg"},
  "fund": {"EWY": "EWY.svg", "KORU": "KORU.svg", "KRE": "KRE.svg"},
  "commodity": {"GOLD": "GOLD.svg"},
  "currency": {"EUR": "EUR.svg", "GBP": "GBP.svg"}
};

export const ASSET_PLATE =
{
  "crypto": ["ADA", "ETH", "MEGA", "NEAR", "ONDO", "WLD", "XRP"],
  "stock": ["AAPL", "AMD", "ARM", "AVGO", "BAC", "CSCO", "JPM", "META"],
  "fund": [],
  "commodity": [],
  "currency": []
};
