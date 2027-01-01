"""On a phone a table becomes one card per row, and each value carries its column's name. The names
used to be fixed in the style sheet by position, those of one trades table, so every other table
read "Opened" and "Side" too. Each table marked ``twlab`` now names its own values with ``data-label``."""
import re
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1] / "dashboard"


def _tables():
    for f in ("trading.js", "detail.js"):
        src = (DASH / "static" / f).read_text()
        for m in re.finditer(r'<div class="tw twlab"><table><thead>(.*?)</thead>', src, re.S):
            head = [re.sub(r"\$\{.*\}|<[^>]*>", "", h, flags=re.S).strip()
                    for h in re.findall(r"<th[ >](.*?)</th>", m.group(1).replace("<th>", "<th >"), re.S)]
            yield f, [h.split(">")[-1] for h in head], src[max(0, m.start() - 2600):m.start() + 2600]


def test_the_style_sheet_names_no_column_itself():
    css = (DASH / "dashboard.html").read_text()
    assert not re.search(r"\.tw table td:nth-child\(\d+\)::before", css)
    assert not re.search(r"\.twlab table td:nth-child\(\d+\)::before", css)
    assert ".twlab table td::before{content:attr(data-label)" in css


@pytest.mark.parametrize("first, labels", [
    ("Opened", ["Opened", "Side", "In → out", "Held", "Ended on", "Made", "R"]),
    ("Block", ["Block", "Period", "Return", "Worst drop", "Trades", "Profit factor"]),
    ("Market", ["Side", "Quantity", "Entry", "Unrealized P/L", "Liquidation", "Stop", "Target", "Exchange", "Opened"]),
])
def test_each_wide_table_names_its_own_values(first, labels):
    _, _, near = next(t for t in _tables() if t[1][0] == first)
    for x in labels:
        assert f'data-label="{x}"' in near, x


def test_the_limits_table_names_its_two_values():
    """In the redesign its rows are labelled like those of every other table that stacks."""
    for _, head, near in _tables():
        if head[0] == "Limit" and len(head) == 2:
            row = near[near.index("rows.map(([k, v, d])"):]
            assert re.findall(r'data-label="(.*?)"', row[:row.index("</tr>")]) == ["Limit", "Value"]
            return
    raise AssertionError("the limits table is gone")


def test_a_table_that_is_not_marked_gets_no_label():
    """The recommended limits stack name, amount and explanation, and need none."""
    css = (DASH / "dashboard.html").read_text()
    assert not re.search(r"\.tw table td(\[data-label\])?::before", css)
    src = (DASH / "static" / "trading.js").read_text()
    assert src.count('<div class="tw"><table>') == 1 and '<div class="tw"><table><thead><tr><th>Limit</th><th class="num">Recommended</th>' in src
