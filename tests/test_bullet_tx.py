"""Prove the Bullet Borsh encoder byte for byte.

Every ``GOLDEN_*`` value below was produced by the official ``bullet-exchange-interface`` 0.17.1
crate's own serializer (a tiny Rust program that builds the same transaction and prints
``hex::encode(borsh::to_vec(..))``). If this test passes, the Python encoder in ``bullet_tx``
produces exactly the bytes the venue's own code produces. No network, no keys.
"""
from decimal import Decimal

from dashboard.adapters import bullet_tx as tx

CHAIN = bytes([0x11] * 32)


def h(b: bytes) -> str:
    return b.hex()


# ---------------------------------------------------------------- PositiveDecimal

def test_positive_decimal_matches_rust_decimal_golden_bytes():
    cases = {
        "0": "00000000000000000000000000000000",
        "1": "00000000000000000100000000000000",
        "123.45": "00000200000000003930000000000000",
        "50000": "000000000000000050c3000000000000",
        "0.01": "00000200000000000100000000000000",
        "0.001": "00000300000000000100000000000000",
        "4294967296": "00000000000000000000000001000000",            # 2**32 -> mid word
        "4294967297": "00000000000000000100000001000000",            # lo and mid
        "18446744073709551616": "00000000010000000000000000000000",  # 2**64 -> hi word
        "79228162514264337593543950335": "00000000ffffffffffffffffffffffff",  # 2**96 - 1
    }
    for value, want in cases.items():
        assert h(tx.positive_decimal(Decimal(value))) == want, value


def test_positive_decimal_refuses_negative_and_too_many_places():
    import pytest
    with pytest.raises(ValueError):
        tx.positive_decimal(Decimal("-1"))
    with pytest.raises(ValueError):
        tx.positive_decimal(Decimal("0." + "0" * 29 + "1"))


# ---------------------------------------------------------------- whole signing payloads

GOLDEN_SIMPLE = ("00070014010001000000000000000000000050c3000000000000000002000000000001000000000000000"
                 "003000000000002070000000000000000000000000000008096980000000000000000000000000000111"
                 "1111111111111001111111111111111111111111111111111111111111111111111111111111111")

GOLDEN_STOP = ("00070014010001000000000000000000000050c300000000000000000200000000000100000000000000000300"
               "012a000000000000000100010000000000000000e0ab0000000000000000000000000000c8af0000000000000"
               "0030000010002070000000000000000000000000000008096980000000000000000000000000000111111111"
               "1111111001111111111111111111111111111111111111111111111111111111111111111")

GOLDEN_CANCEL_ALL = ("0007001d000207000000000000000000000000000000809698000000000000000000000000000011111"
                     "11111111111001111111111111111111111111111111111111111111111111111111111111111")

GOLDEN_CANCEL_ONE = ("0007001601000100000000012a00000000000000000207000000000000000000000000000000809698000"
                     "00000000000000000000000001111111111111111001111111111111111111111111111111111111111"
                     "111111111111111111111111")

GOLDEN_OVERRIDE = "00070014010001000000000000000000000050c300000000000000000200000000000100000000000000000300000000000207000000000000000000000000000000809698000000000000000000000000000011111111111111110102020202020202020202020202020202020202020202020202020202020202021111111111111111111111111111111111111111111111111111111111111111"

def test_place_orders_simple_payload():
    payload = tx.place_orders_payload(
        CHAIN, market_id=1,
        orders=[tx.new_order(Decimal("50000"), Decimal("0.01"), tx.SIDE_BID, tx.OT_IOC, False)],
        replace=False, sub_account_index=None, window_nonce=7, max_fee=10_000_000)
    assert h(payload) == GOLDEN_SIMPLE


def test_place_orders_with_attached_stop_payload():
    sl = tx.tpsl_leg(Decimal("44000"), Decimal("45000"), tx.OT_IOC, tx.TPC_MARK)
    order = tx.new_order(Decimal("50000"), Decimal("0.01"), tx.SIDE_BID, tx.OT_IOC, False,
                         coid=42, tpsl=tx.pending_tpsl(tp=None, sl=sl, dynamic_size=False))
    payload = tx.place_orders_payload(CHAIN, market_id=1, orders=[order], replace=False,
                                      sub_account_index=0, window_nonce=7, max_fee=10_000_000)
    assert h(payload) == GOLDEN_STOP


def test_cancel_all_payload():
    payload = tx.cancel_all_payload(CHAIN, sub_account_index=None, window_nonce=7, max_fee=10_000_000)
    assert h(payload) == GOLDEN_CANCEL_ALL


def test_cancel_one_payload():
    payload = tx.cancel_orders_payload(
        CHAIN, market_id=1, cancels=[tx.cancel_order_arg(order_id=None, coid=42)],
        sub_account_index=None, window_nonce=7, max_fee=10_000_000)
    assert h(payload) == GOLDEN_CANCEL_ONE


def test_address_override_and_wire():
    owner = bytes([0x02] * 32)
    payload = tx.place_orders_payload(
        CHAIN, market_id=1,
        orders=[tx.new_order(Decimal("50000"), Decimal("0.01"), tx.SIDE_BID, tx.OT_IOC, False)],
        replace=False, sub_account_index=None, window_nonce=7, max_fee=10_000_000,
        address_override=owner)
    assert h(payload) == GOLDEN_OVERRIDE
    wire = tx.wire_from_payload(payload, pub_key=bytes([0x09] * 32), signature=bytes([0x08] * 64))
    # the wire form is 0x00 + sig(64) + pubkey(32) + the unsigned tx (payload without the
    # version byte and trailing chain hash)
    assert wire == tx.u8(0) + bytes([0x08] * 64) + bytes([0x09] * 32) + payload[1:-32]
    # and that equals the crate's golden wire bytes
    expected = ("00" + "08" * 64 + "09" * 32
                + GOLDEN_OVERRIDE[2:-64])   # drop "00" version and the 32-byte (64 hex) chain hash
    assert h(wire) == expected
