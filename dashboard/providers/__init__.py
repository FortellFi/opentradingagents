"""Candle sources shipped with opentradingagents. ``data.py`` is the registry that picks one.

A source is anything with ``candles(symbol, timeframe, bars)``; ``forming(symbol, timeframe)``
is optional and only used live. Your own go in ``~/.opentradingagents/data/<name>.py``.
"""
