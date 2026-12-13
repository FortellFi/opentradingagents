"""Build and sign a Bullet transaction, byte for byte, in pure Python.

Bullet (the successor of Zeta Markets) is a Solana "network extension": a sequenced rollup built
on the Sovereign SDK. An order is NOT a plain REST call and NOT a Solana transaction. It is a
Bullet transaction: a Borsh-serialized call, signed with an ed25519 key, base64-encoded and sent
to the sequencer (``POST /tx/submit``).

Why this module exists, and why it is safe. The brief's rule for a signing venue is to decode and
check EVERYTHING before signing. Here there is nothing to decode: this adapter never signs bytes
another program built. It ASSEMBLES the exact typed call it wants -- "place these orders on this
market", or "cancel" -- and serializes that itself. The signed bytes can therefore only be the
call this code wrote; a place/cancel call has no field that could move money out, and the Bullet
account model keeps withdrawals to the main wallet anyway (see ``bullet.py``).

The byte layout is taken from the official interface crate ``bullet-exchange-interface`` 0.17.1
(MIT, github.com/bulletxyz, published to crates.io) and the ``bullet-rust-sdk``. Every function
here is checked, in ``tests/test_bullet_tx.py``, against golden byte vectors produced by that
crate's own serializer, so the encoding is proven rather than guessed.

The signed payload (what the key signs) is::

    0x00                      # TransactionSigningPayload::V0
    borsh(UnsignedTransaction)#   runtime_call, uniqueness, details, address_override
    chain_hash[32]            # domain separator; binds the signature to one network

and the wire transaction (what ``/tx/submit`` receives, base64 of its Borsh) is::

    0x00  signature[64]  pub_key[32]  borsh(UnsignedTransaction)

Borsh here: integers little-endian; ``bool`` is one byte; ``Option`` is a 1-byte tag (0/1) then
the value; ``Vec`` is a u32 length then the items; an enum with ``#[borsh(use_discriminant)]`` is
its explicit ``repr(u8)`` value then the variant's fields in declaration order.
"""
from decimal import Decimal
from typing import List, Optional

# ---- enum discriminants (from bullet-exchange-interface 0.17.1) ----
PAYLOAD_V0 = 0
RUNTIME_EXCHANGE = 7          # RuntimeCall::Exchange
CALL_USER = 0                 # CallMessage::User
USER_PLACE_ORDERS = 20        # UserAction::PlaceOrders
USER_CANCEL_ORDERS = 22       # UserAction::CancelOrders
USER_CANCEL_ALL_ORDERS = 29   # UserAction::CancelAllOrders
UNIQ_WINDOW = 2               # UniquenessData::Window

SIDE_BID, SIDE_ASK = 0, 1     # Side (a long buys = Bid; a short sells = Ask)
# OrderType
OT_LIMIT, OT_POST_ONLY, OT_FILL_OR_KILL, OT_IOC = 0, 1, 2, 3
# TriggerPriceCondition
TPC_MARK, TPC_ORACLE, TPC_LAST_TRADE = 0, 1, 2

MAX_U96 = (1 << 96) - 1
MAX_SCALE = 28                # rust_decimal's maximum scale


# ---------------------------------------------------------------- borsh primitives

def u8(n: int) -> bytes:
    return bytes([n & 0xFF])


def u16(n: int) -> bytes:
    return int(n).to_bytes(2, "little")


def u32(n: int) -> bytes:
    return int(n).to_bytes(4, "little")


def u64(n: int) -> bytes:
    return int(n).to_bytes(8, "little")


def u128(n: int) -> bytes:
    return int(n).to_bytes(16, "little")


def boolean(b: bool) -> bytes:
    return b"\x01" if b else b"\x00"


def option(value: Optional[bytes]) -> bytes:
    return b"\x00" if value is None else b"\x01" + value


def vec(items: List[bytes]) -> bytes:
    return u32(len(items)) + b"".join(items)


def positive_decimal(value) -> bytes:
    """A ``PositiveDecimal`` (rust_decimal 1.43.0 Borsh): 16 bytes, four little-endian u32 words
    in the order flags, hi, lo, mid. The mantissa is ``lo + (mid << 32) + (hi << 64)``; the scale
    (number of decimal places) lives in byte 2 of the flags. Refuses a negative number.

    Proven against the crate: Decimal("123.45") -> 00000200 00000000 39300000 00000000."""
    d = value if isinstance(value, Decimal) else Decimal(str(value))
    if d < 0:
        raise ValueError("a price or size cannot be negative")
    sign, digits, exp = d.as_tuple()
    mantissa = 0
    for digit in digits:
        mantissa = mantissa * 10 + digit
    if exp > 0:                       # e.g. 5e1: fold the positive exponent into the mantissa
        mantissa *= 10 ** exp
        scale = 0
    else:
        scale = -exp
    if scale > MAX_SCALE:
        raise ValueError(f"price/size has more than {MAX_SCALE} decimal places")
    if mantissa > MAX_U96:
        raise ValueError("price or size is too large to encode")
    flags = (scale & 0xFF) << 16      # sign stays 0: already refused a negative
    lo = mantissa & 0xFFFFFFFF
    mid = (mantissa >> 32) & 0xFFFFFFFF
    hi = (mantissa >> 64) & 0xFFFFFFFF
    return u32(flags) + u32(hi) + u32(lo) + u32(mid)


# ---------------------------------------------------------------- order structs

def client_order_id(n: Optional[int]) -> Optional[bytes]:
    return None if n is None else u64(n)


def tpsl_leg(order_price, trigger_price, order_type: int = OT_IOC,
             price_condition: int = TPC_MARK) -> bytes:
    """One Tpsl: order_price, trigger_price, price_condition, order_type."""
    return (positive_decimal(order_price) + positive_decimal(trigger_price)
            + u8(price_condition) + u8(order_type))


def pending_tpsl(tp: Optional[bytes], sl: Optional[bytes], dynamic_size: bool = False) -> bytes:
    """PendingTpslPair: TpslPair { tp: Option<Tpsl>, sl: Option<Tpsl> } then dynamic_size bool."""
    return option(tp) + option(sl) + boolean(dynamic_size)


def new_order(price, size, side: int, order_type: int, reduce_only: bool,
              coid: Optional[int] = None, tpsl: Optional[bytes] = None) -> bytes:
    """NewOrderArgs, in declaration order."""
    return (positive_decimal(price) + positive_decimal(size) + u8(side) + u8(order_type)
            + boolean(reduce_only) + option(client_order_id(coid)) + option(tpsl))


def cancel_order_arg(order_id: Optional[int] = None, coid: Optional[int] = None) -> bytes:
    """CancelOrderArgs { order_id: Option<OrderId>, client_order_id: Option<ClientOrderId> }.
    OrderId here is the server u64 id."""
    return option(None if order_id is None else u64(order_id)) + option(client_order_id(coid))


# ---------------------------------------------------------------- the three calls we ever make

def _details(chain_hash: bytes, max_fee: int, priority_fee_bips: int) -> bytes:
    """TxDetails in Borsh declaration order: max_priority_fee_bips (u64), max_fee (u128),
    gas_limit (Option, always None here), chain_hash_fragment (u64 = first 8 chain-hash bytes LE)."""
    fragment = int.from_bytes(chain_hash[:8], "little")
    return u64(priority_fee_bips) + u128(max_fee) + option(None) + u64(fragment)


def _wrap(body: bytes, chain_hash: bytes, window_nonce: int, max_fee: int,
          priority_fee_bips: int, address_override: Optional[bytes]) -> bytes:
    """Wrap a UserAction body into the V0 signing payload (what the key signs)."""
    unsigned = (u8(RUNTIME_EXCHANGE) + u8(CALL_USER) + body
                + u8(UNIQ_WINDOW) + u64(window_nonce)
                + _details(chain_hash, max_fee, priority_fee_bips)
                + option(address_override))
    return u8(PAYLOAD_V0) + unsigned + chain_hash


def place_orders_payload(chain_hash: bytes, market_id: int, orders: List[bytes], replace: bool,
                         sub_account_index: Optional[int], window_nonce: int, max_fee: int,
                         priority_fee_bips: int = 0,
                         address_override: Optional[bytes] = None) -> bytes:
    body = (u8(USER_PLACE_ORDERS) + u16(market_id) + vec(orders) + boolean(replace)
            + option(None if sub_account_index is None else u8(sub_account_index)))
    return _wrap(body, chain_hash, window_nonce, max_fee, priority_fee_bips, address_override)


def cancel_orders_payload(chain_hash: bytes, market_id: int, cancels: List[bytes],
                          sub_account_index: Optional[int], window_nonce: int, max_fee: int,
                          priority_fee_bips: int = 0,
                          address_override: Optional[bytes] = None) -> bytes:
    body = (u8(USER_CANCEL_ORDERS) + u16(market_id) + vec(cancels)
            + option(None if sub_account_index is None else u8(sub_account_index)))
    return _wrap(body, chain_hash, window_nonce, max_fee, priority_fee_bips, address_override)


def cancel_all_payload(chain_hash: bytes, sub_account_index: Optional[int], window_nonce: int,
                       max_fee: int, priority_fee_bips: int = 0,
                       address_override: Optional[bytes] = None) -> bytes:
    body = (u8(USER_CANCEL_ALL_ORDERS)
            + option(None if sub_account_index is None else u8(sub_account_index)))
    return _wrap(body, chain_hash, window_nonce, max_fee, priority_fee_bips, address_override)


def wire_from_payload(signing_payload: bytes, pub_key: bytes, signature: bytes) -> bytes:
    """The wire SignedTransaction: 0x00, signature[64], pub_key[32], then the unsigned
    transaction (the signing payload without its leading version byte and trailing chain hash).
    The signature must be over the whole ``signing_payload``."""
    if len(signature) != 64 or len(pub_key) != 32:
        raise ValueError("signature must be 64 bytes and the public key 32 bytes")
    unsigned = signing_payload[1:-32]
    return u8(PAYLOAD_V0) + signature + pub_key + unsigned
