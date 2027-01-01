"""A venue error that echoes a key never shows it: not in the plain sentence, not in the detail,
not in the journal, an alert, the CLI or a shared report. Ordinary error text is unchanged.
Every key here is made up."""
import json

import pytest

from dashboard import plain_words, secret_scan, share, state, trader  # chat/alerts not on this branch

KEY = "Zq7XpL2mN9vR4tY8wB3cD6fG1hJ5kS0a"            # 32 mixed letters and digits
KEY29 = "Zq7XpL2mN9vR4tY8wB3cD6fG1hJ5k"             # 29: short enough to slip a whole-run test
HEXKEY = "9f" + "3a7c1e5b" * 8                      # 66 hex
B58 = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"
JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ1c2VyMTIzIn0.dBjftJeZ4CVPmB92K27uhbUJU1p1r_wW1gFWFOEjXk"
JWT_NONE = "eyJhbGciOiJub25lIn0.eyJzdWIiOiIxIn0."      # unsigned: empty signature
PEM_BODY = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQ"
PEM = f"-----BEGIN PRIVATE KEY-----\n{PEM_BODY}\n-----END PRIVATE KEY-----"
SECRETS = (KEY, KEY29, HEXKEY, B58, JWT, JWT_NONE, PEM_BODY, JWT.split(".")[1], JWT.split(".")[2])


def _venue(body: str, path: str = "/v1/orders") -> str:
    return f"Fortell POST {path} failed (400): {body}"


CASES = {
    "middle": _venue(json.dumps({"error": f"bad key {KEY} for this account"})),
    "end with a full stop": _venue(json.dumps({"error": f"invalid api key {KEY}."})),
    "in quotes": _venue(json.dumps({"message": f'key "{KEY}" is not allowed'})),
    "in a url path": _venue(json.dumps({"error": f"no key at /v1/keys/{KEY29}/status"}), f"/v1/keys/{KEY29}/status"),
    "in a query string": _venue(json.dumps({"error": f"rejected ?apiKey={KEY29}&x=1"}), f"/v1/orders?apiKey={KEY29}&x=1"),
    "jwt": _venue(json.dumps({"error": f"token {JWT} expired"})),
    "unsigned jwt": _venue(json.dumps({"error": f"token {JWT_NONE} expired"})),
    "pem block": _venue(json.dumps({"error": f"cannot parse {PEM}"})),
    "base58 key": _venue(json.dumps({"error": f"signer {B58} not allowed"})),
    "hex key": _venue(json.dumps({"error": f"secret {HEXKEY} is wrong"})),
    "our own sentence": f"the venue refused key {KEY}.",
    "a key after a colon": f"login failed for user:{KEY29}",
    "a key before a comma": f"key {KEY29}, then a retry",
}


def _clean(out) -> None:
    text = json.dumps(out, default=str)
    for s in SECRETS:
        assert s not in text


@pytest.mark.parametrize("name", sorted(CASES))
def test_no_key_in_any_field_or_the_detail(name):
    raw = CASES[name]
    row = {"event": "failed", "error": raw, "reason": raw, "account_loss_error": raw, "reasons": [raw, "ok"]}
    out = plain_words.fields(row)
    _clean(out)
    assert "[hidden]" in out["error"] and "[hidden]" in out["reasons"][0]
    _clean(plain_words.plain(raw))
    _clean(plain_words.payload({"trades": [row], "nested": {"x": row}}))
    _clean(plain_words.fields({"error": "short", "detail": raw}))     # a detail of its own


@pytest.mark.parametrize("name", sorted(CASES))
def test_no_key_in_the_journal_an_alert_or_a_share(name):
    raw = CASES[name]
    trader._journal("failed", connection="c1", strategy="s", symbol="BTCUSDT", error=raw,
                    reasons=[raw], detail=raw, warnings=[raw], order_id="ota-de3e38db42e0eeaf302a")
    on_disk = (state.home() / trader.JOURNAL).read_text()
    for s in SECRETS:
        assert s not in on_disk
    assert "ota-de3e38db42e0eeaf302a" in on_disk                       # the order id stays
    _clean(share.redact(raw))


ORDINARY = [
    "Order ota-de3e38db42e0eeaf302a was not found.",
    "otaab12cd34ef56ab78cd90ef1 was rejected by the venue",
    "cloid 0x6f7461ababababababababababababab is unknown",
    "BTCUSDT 87,123.45 at 2026-12-27T00:00:00Z",
    "order 123456789012 filled at 0.15365",
    "Too small: $4.20 is under the $5.00 minimum.",
    "The stop (55.37) is on the wrong side of the price (56.55).",
    "https://perp-api.phoenix.trade/v1/funding/SOL/rates?startTime=1798290000000&limit=10",
    "Margin is insufficient for klinger-signal-cross on INTC.",
    "mass-index-bulge-reversal-4h stopped: exit signal",
]


@pytest.mark.parametrize("text", ORDINARY)
def test_ordinary_text_is_unchanged(text):
    assert plain_words.plain(text) == text
    assert plain_words.fields({"error": text}) == {"error": text}
    assert "[hidden]" not in share.redact(text)


def test_a_venue_message_is_hidden_before_it_is_cut_to_a_sentence():
    """A key past the 80-character cut must not leave half of itself behind."""
    raw = _venue(json.dumps({"error": "the request was refused because the key that was sent with it, "
                                      f"{KEY}, is not valid"}))
    out = plain_words.plain(raw)
    _clean(out)
    for n in range(12, len(KEY)):
        assert KEY[:n] not in out


def test_an_ordinary_venue_error_reads_as_before():
    raw = 'Binance POST /fapi/v1/order failed (400): {"code":-2019,"msg":"Margin is insufficient."}'
    assert plain_words.plain(raw) == "Binance said: Margin is insufficient."


# ---------------------------------------------------------------- base64 with "/" in it

import re  # noqa: E402

from dashboard import secret_scan  # noqa: E402

B64S = "kT9vQ2mXr8LpWz4NcYb7/HdJ+eF5gS1aUq3oVt6RiE0yGk="       # made up: a slash and a plus
B64M = "aB3dE6gH9jK2mN5pQ8sT/1vW4yZ7bC0eF3gH6jK9/mN2pQ5sT8vW1xY/4zA7=="   # made up: several slashes
B64_CASES = [
    f"secret:{B64S}", f"?secret={B64S}&x=1", f"the key is {B64S}, then", f"the key is {B64S}.",
    f'"{B64S}"', f"apiSecret={B64M}", f"{B64M}", f"token {B64S} expired",
]
READABLE = ["/Users/someone/projects/strategies/fisher-transform-reversal/signal.py",
            "https://api.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&limit=1000",
            "BTC/USDT and ETH/USDC on 2026-12-27 at 00:00:00", "dashboard/static/desk-v3.js:1288",
            "2026-12-27T00:00:00+00:00", "XAU/USD 2,650.40"]


def _old_spans(text):
    """The judge as it was before this change (two levels, runs without . : & ? ,)."""
    run_re = re.compile(r"[A-Za-z0-9][A-Za-z0-9+/=_\-]{6,}")
    piece_re = re.compile(r"[A-Za-z0-9+/_\-]+=*")
    spans = [[m.start(), m.end()] for p in secret_scan._SPAN_PATTERNS for m in p.finditer(text)]
    for m in run_re.finditer(text):
        if secret_scan.looks_like_secret_token(m.group()):
            spans.append([m.start(), m.end()])
            continue
        for pm in piece_re.finditer(m.group()):
            if secret_scan.looks_like_secret_token(pm.group()):
                spans.append([m.start() + pm.start(), m.start() + pm.end()])
    return spans


def _covered(spans, n):
    out = [False] * n
    for a, b in spans:
        for i in range(a, b):
            out[i] = True
    return out


@pytest.mark.parametrize("text", B64_CASES)
def test_a_base64_secret_with_slashes_is_hidden_whole(text):
    out = secret_scan.scrub_secrets(text)
    for frag in (B64S, B64M) + tuple(B64S.split("/")) + tuple(x for x in B64M.split("/") if len(x) > 3):
        if frag in text and len(frag) >= 8:
            assert frag not in out, (text, out)
    _clean(plain_words.plain(text))


@pytest.mark.parametrize("text", READABLE)
def test_paths_urls_dates_and_pairs_stay_readable(text):
    assert secret_scan.scrub_secrets(text) == text


@pytest.mark.parametrize("text", B64_CASES + READABLE + list(CASES.values()))
def test_nothing_hidden_before_is_shown_now(text):
    before = _covered(_old_spans(text), len(text))
    now = _covered(secret_scan._secret_spans(text), len(text))
    assert all(n or not b for b, n in zip(before, now)), text


@pytest.mark.parametrize("label", ["API key", "API secret", "secret key", "access token", "private key"])
def test_a_label_written_with_a_space_hides_its_value(label):
    # "API key: value" is how people and venues write it; the value is short and plain, so only
    # the label can show it is a key
    out = secret_scan.scrub_secrets(f"{label}: plainvalue42")
    assert "plainvalue42" not in out, out


def test_a_spaced_label_without_a_value_stays_readable():
    text = "the API key is missing, so nothing was sent"
    assert secret_scan.scrub_secrets(text) == text
