"""`opentradingagents` command line. Every command prints JSON so agents can parse it."""
import argparse
import calendar
import json
import math
import os
import re
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

from . import (__version__, accounts, after_entry, alerts, auto_draft, auto_ideas, backtest, book_check, book_record, busy, case_against, certs, chat as chat_mod, codecheck, costs as costs_mod, dashboard, data, deflated, deployments, events, exits,
               fewtrades, fingerprint, first_run, floor_odds, funding as funding_mod, ideas, inputs as inputs_mod, kept, late_entry, late_signal, leadtime, lessons, library, liquidation,
               live_accounts, live_check, logchain, losing_streak, market_alerts, markets, nearby, news_sources, newsgate, odds, paper, paper_account, paper_group, pauses, pooled,
               random_entry, review, risk, sceptic, sessions, share, size_rule, sources, spec, state, switchoff, testplan,
               trader, universes, variants, versions, weights, whatif)
from . import plain_words, second_build
from .providers import cftc, sec_13f, sec_edgar, sec_form4, treasury


def _print(obj) -> None:
    if isinstance(obj, dict) and kept.status():   # what this command kept in memory ends with it
        obj = {**obj, "error": f"This could not be saved ({kept.status()['error']}), so it has no effect once this "
                               f"command ends. Orders to close that it sent did go out. Free some space and run it "
                               f"again, or do it on the dashboard page."}
    # errors and reasons in plain words, the original beside each as ``detail`` (plain_words.py)
    json.dump(plain_words.payload(obj), sys.stdout, indent=2, default=str)
    sys.stdout.write("\n")


def _source(args, strategy: spec.Strategy, cfg) -> str:
    """--data wins, then the strategy's own `data:`, then the config default."""
    return getattr(args, "data", None) or strategy.data or cfg["data"]["source"]


def _candles(args, strategy: spec.Strategy, cfg, bars: int) -> List[dict]:
    return data.load(_source(args, strategy, cfg), args.symbol, strategy.timeframe, bars)


def _params(pairs: Optional[List[str]]) -> dict:
    out = {}
    for p in pairs or []:
        k, _, v = p.partition("=")
        try:
            out[k] = json.loads(v)
        except json.JSONDecodeError:
            out[k] = v
    return out


def cmd_init(args) -> None:
    path = state.init_config(force=args.force)
    _print({"config": str(path), "home": str(state.home())})


def cmd_list(args) -> None:
    if getattr(args, "inputs", False):
        _print(inputs_mod.describe())
        return
    if getattr(args, "sources", False):
        _print({"sources": data.sources() + ["csv:<path>", "-"],
                "default": state.load_config()["data"]["source"]})
        return
    if getattr(args, "universes", False):
        _print({"universes": universes.summary(), "yours_go_in": str(universes.user_dir()),
                "note": "Each list is today's members, so a backtest over it carries "
                        "survivorship bias."})
        return
    rows, now = [], versions.in_play()
    for name, folder in spec.discover().items():
        try:
            s = spec.load_strategy(folder)
            bt = folder / "backtest.json"
            summary = json.loads(bt.read_text())["all"] if bt.exists() else None
            rows.append({"name": s.name, "built": s.built, "mode": s.mode, "timeframe": s.timeframe,
                         "markets": s.markets, "data": s.data,
                         "tags": s.tags, "description": s.description,
                         "backtest": {k: summary[k] for k in ("return_pct", "max_drawdown_pct", "trades", "sharpe")}
                         if summary else None, **deployments.auto_code(s.name, now=now)})
        except spec.SpecError as e:
            rows.append({"name": name, "error": str(e)})
    if not rows:
        # Nothing ships prebuilt: a strategy exists once Claude has written one. An empty
        # list is the normal first state, so it says what to do rather than reading as a
        # broken install.
        _print({"strategies": [], "written_to": str(spec.user_dir()),
                "next": "Nothing has been written yet. Describe an idea to Claude, or ask it to "
                        "compose one from the library (`opentradingagents library`)."})
        return
    _print(rows)


def cmd_show(args) -> None:
    s = spec.get(args.name)
    out = {"name": s.name, "version": s.version, "author": s.author, "license": s.license, "mode": s.mode,
           "markets": s.markets, "timeframe": s.timeframe, "lookback": s.lookback, "params": s.params,
           "risk": s.risk, "tags": s.tags, "data": s.data, "path": str(s.path),
           "exits": exits.describe(exits.effective(s, state.load_config()), s.timeframe),
           "built_from": s.built_from, "case_against": s.case_against, "description": s.description}
    if s.inputs:
        out["inputs"] = s.inputs
    if s.warnings:
        out["warnings"] = s.warnings
    _print({**out, **deployments.auto_code(s.name)})


def cmd_validate(args) -> None:
    found = spec.discover()
    names = args.names or list(found)
    report, ok = [], True
    try:  # the default every strategy inherits is checked once, with the strategies
        bad = exits.validate(state.load_config()["execution"].get("exits"), "execution.exits")
    except Exception as e:  # noqa: BLE001 - an unreadable config.yaml is a failure to report
        bad = [f"config.yaml could not be read: {e}"]
    if bad:
        ok = False
        report.append({"name": "config.yaml", "ok": False, "error": "; ".join(bad)})
    for n in names:
        try:
            s = spec.load_strategy(found[n]) if n in found else spec.get(n)
            warns = {"warnings": s.warnings} if s.warnings else {}
            if not s.built:
                report.append({"name": n, "ok": True, "built": False,
                               "note": "an idea with no signal.py yet", **warns})
                continue
            # The code check reads signal.py for mistakes and runs generate() on synthetic
            # candles, in a separate process, with declared inputs a mix of values and unknowns.
            # Static checks come first; code that reaches outside the calculation is reported but
            # NOT run. Errors fail validation; warnings do not.
            checks = codecheck.check(s)
            if s.inputs:
                src = s.data or state.load_config()["data"]["source"]
                try:
                    inputs_mod.require(s, src)
                except inputs_mod.InputsError as e:
                    warns = {"warnings": list(s.warnings) + [str(e)]}
            row = {"name": n, "ok": not checks["errors"], "checks": checks, **warns}
            if s.is_universe:
                row["universe"] = s.universe.get("kind")
            if checks["errors"]:
                ok = False
            report.append(row)
        except Exception as e:  # noqa: BLE001 - report every failure
            ok = False
            report.append({"name": n, "ok": False, "error": str(e)})
    _print(report)
    if not ok:
        sys.exit(1)


def _universe_symbols(args, strategy: spec.Strategy) -> List[str]:
    """Which symbols a universe strategy is tested over: --symbols wins, then a basket's own
    list, then `markets:`. A dynamic universe names where its members come from, but nothing
    resolves an index to its constituents yet, so say that rather than guess a list."""
    if getattr(args, "symbols", None):
        return [x.strip().upper() for x in args.symbols.split(",") if x.strip()]
    syms = strategy.symbols
    if len(syms) >= 2:
        return syms
    why = f"{strategy.name} ranks symbols against each other, so it needs at least two."
    if strategy.universe.get("kind") == "dynamic":
        why += (f" It picks them from {strategy.universe.get('source')!r}, and nothing here "
                f"turns that into a list of symbols yet.")
    raise SystemExit(why + " Pass them with --symbols A,B,C.")


def _exits(args, s: spec.Strategy, cfg: dict) -> dict:
    """The exits this backtest runs with: the strategy's under this config, with any
    ``--time-limit`` or ``--trail`` given on the command line on top (``off`` switches it off)."""
    rules = exits.effective(s, cfg)
    tl = getattr(args, "time_limit", None)
    if tl is not None:
        tl = None if tl.lower() in ("off", "none") else (int(tl) if tl.isdigit() else tl)
        bad = exits.validate({"time_limit": tl}, "--time-limit")
        if bad:
            raise SystemExit("; ".join(bad))
        rules = exits.merge(rules, {"time_limit": tl})
    tr = getattr(args, "trail", None)
    if tr is not None:
        if tr.lower() in ("off", "none"):
            ts = None
        else:
            act, _, dist = tr.partition(":")
            try:
                ts = {"activation_r": float(act), "distance_r": float(dist)}
            except ValueError:
                raise SystemExit(f"--trail takes ACTIVATION_R:DISTANCE_R, e.g. 1.0:0.5, got {tr!r}")
        bad = exits.validate({"trailing_stop": ts}, "--trail")
        if bad:
            raise SystemExit("; ".join(bad))
        rules = exits.merge(rules, {"trailing_stop": ts})
    return rules


def _costs(args, cfg: dict, s: spec.Strategy, symbol: Optional[str] = None) -> dict:
    """The costs this backtest charges and where they came from (see costs.py): the venue's fee,
    the user's measured slippage once there are enough fills (else the venue's), and funding
    from the venue's settled history unless --funding-bps is typed."""
    return costs_mod.charge(cfg, s.name, symbol, venue=args.venue, fee_bps=args.fee_bps,
                            slippage_bps=args.slippage_bps, measured=True,
                            stop_slippage_bps=args.stop_slippage_bps, funding_bps=args.funding_bps,
                            source=_source(args, s, cfg))


def _funding_for(charged: dict, symbol: str, candles: List[dict], timeframe: str) -> dict:
    """The settlements one market pays over ``candles`` (see funding.py)."""
    p = funding_mod.for_market(charged["funding"], symbol)
    return funding_mod.events_for(p, symbol, candles[0]["ts"], candles[-1]["ts"] + data.timeframe_ms(timeframe))


def _cost_block(res: dict, charged: dict, infos: List[dict]) -> None:
    """The costs of a run as they are printed, saved and shared: the rates and where each came from,
    how funding was charged, and what each cost took. Only allowed fields pass (costs.public)."""
    res["costs"] = costs_mod.public({
        **res["costs"], **charged, "model": backtest.COSTS_MODEL, "charged_usd": res["cost_usd"],
        "funding": funding_mod.summary(funding_mod.together(infos), res["cost_usd"])})


def _open_stop_arg(text: str) -> float:
    try:
        return sessions.open_stop_r(text)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e))


def _open_stop_for(args, cfg: dict, source: str, symbol: str, timeframe: str) -> Optional[dict]:
    """What a stop hit at the real market's open costs on this market (sessions.py), or None for a
    market with no hours of its own. A market Phoenix listed lately is looked up first."""
    if source in ("phoenix", "fortell"):
        data.phoenix.learn_stocks(symbol)
    return sessions.open_stop(cfg, source, symbol, timeframe, typed=getattr(args, "open_stop_cost", None))


def _day(ms: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ms / 1000))


def _until_arg(text: str) -> int:
    """``--until``: the start of a day (UTC) in ms. Only candles closed by then are used."""
    try:
        at = calendar.timegm(time.strptime(text, "%Y-%m-%d")) * 1000
    except ValueError:
        raise argparse.ArgumentTypeError("a date as YYYY-MM-DD") from None
    if at > time.time() * 1000:
        raise argparse.ArgumentTypeError("a date in the past")
    return at


def _history(args, source: str, symbols: List[str], timeframe: str):
    """The candles of a run, ``(by market, skipped)``. With ``--until`` the same number of them, before that day."""
    until, newer = getattr(args, "until", None), 0
    if until:
        size = data.timeframe_ms(timeframe)
        newer = int((time.time() * 1000 - until) // size) + 2
    if len(symbols) > 1:
        got, skipped = data.load_many(source, symbols, timeframe, args.bars + newer)
    else:
        got, skipped = {symbols[0]: data.load(source, symbols[0], timeframe, args.bars + newer)}, []
    if until:
        for m in list(got):
            got[m] = [c for c in got[m] if c["ts"] + size <= until][-args.bars:]
            if len(got[m]) < data.MIN_BARS:
                skipped.append({"symbol": m, "error": f"only {len(got.pop(m))} candles before {_day(until)}, "
                                                      f"need at least {data.MIN_BARS}"})
        if len(got) < min(2, len(symbols)):
            raise SystemExit("too few prices: " + "; ".join(f"{x['symbol']}: {x['error']}" for x in skipped))
    return got, skipped


def _plan_now(args, s, cfg: dict, source: str, markets: List[List[str]], costs_for) -> dict:
    """What a backtest does, in the words a test plan keeps (``testplan.differences``). The same
    function writes the plan and reads a run, so the two never name a setting differently.
    ``costs_for`` gives the costs of one market list."""
    def cost(m):
        # a strategy that ranks markets trades to weights and has no stop, so it never pays this one
        stops = [] if s.is_universe else [r["extra_r"] for r in (
            _open_stop_for(args, cfg, source, x, s.timeframe) for x in m) if r]
        return {**testplan.cost_terms(costs_for(m)), **({"open_stop_r": max(stops)} if stops else {})}
    # the event pause in force on each market; a pooled or ranked run does not apply it
    rec = {testplan.market_word(m): events.rule_record(events.gate_for(s, m[0])) for m in markets if len(m) == 1}
    held = {k: v for k, v in rec.items() if v}
    # history that stops before a date is another history: a run without it is not the planned one
    bars = f"{args.bars} up to {_day(args.until)}" if getattr(args, "until", None) else args.bars
    return {"markets": markets, "timeframe": s.timeframe, "bars": bars, "data_source": source,
            "holdout_pct": args.holdout or 0, "oos_gap": str(args.oos_gap),
            "exits": None if s.is_universe else _exits(args, s, cfg), "rules": dict(cfg["rules"]),
            "costs": {testplan.market_word(m): cost(m) for m in markets}, **({"event_pause": held} if held else {})}


#: The backtest flags a test plan locks. ``--plan`` runs with the plan's own.
PLAN_FLAGS = ("symbol", "symbols", "universe", "all_markets", "bars", "data", "venue", "fee_bps", "slippage_bps",
              "funding_bps", "stop_slippage_bps", "open_stop_cost", "time_limit", "trail", "holdout", "oos_gap", "until")


def _typed(args, name: str) -> bool:
    """Whether the user typed this flag, also shortened: a typed value can equal the default."""
    flags = {"--" + k.replace("_", "-") for k in vars(args)}
    want = "--" + name.replace("_", "-")
    return any(t == want or (t not in flags and len(t) > 2 and want.startswith(t))
               for t in (a.split("=", 1)[0] for a in args.argv if a.startswith("--")))


def _use_plan(args, s) -> None:
    """``backtest --plan``: run with the settings of the strategy's latest test plan. A typed setting
    that is not the plan's is refused, never dropped in silence."""
    mine = [p for p in testplan.read() if p["strategy"] == s.name]
    if not mine:
        raise ValueError(f"{s.name} has no test plan. Lock one first: opentradingagents test-plan lock {s.name} "
                         f"--why \"why it should make money\"")
    plan = mine[-1]
    if plan["problem"]:
        raise ValueError(f"plan {plan['id']} cannot be run: {plan['problem']}. Lock a new one with --change")
    # a plan from before these costs, or from before --until, names none
    flags = {"open_stop_cost": None, "stop_slippage_bps": None, "until": None, **plan["flags"]}
    planned = flags.pop("symbol") or []
    other = [k for k, v in flags.items() if _typed(args, k) and getattr(args, k) != v]
    if args.symbol and args.symbol.upper() not in planned:
        other.insert(0, "symbol")
    if other:
        names = ", ".join("--" + k.replace("_", "-") for k in other)
        raise ValueError(f"{names} is not what plan {plan['id']} says, so nothing was run. Leave it out, lock a new "
                         f"plan with --change, or run without --plan (that run is then marked as not as planned)")
    for k, v in flags.items():
        setattr(args, k, v)
    if not args.symbol and planned:
        if len(planned) > 1:
            raise ValueError(f"plan {plan['id']} tests {', '.join(planned)} one at a time: pick one with --symbol")
        args.symbol = planned[0]


def _plan_or_refuse(args, s, ti: dict) -> None:
    """With ``--plan``, refuse a run that would not be as planned before any result is shown."""
    if not getattr(args, "plan", False):
        return
    plan = [p for p in ti["plans"] if p["strategy"] == s.name][-1]
    diff = testplan.differences(plan, s, ti["now"], _params(args.param))
    if diff:
        raise ValueError(f"this is not what plan {plan['id']} says, so nothing was run: {'; '.join(diff)}. Pick a "
                         f"planned value, lock a new plan with --change, or run without --plan (that run is then "
                         f"marked as not as planned)")


def _trial_inputs(args, s, fp: Optional[str], this_symbols: List[str],
                  pooled_symbols: Optional[List[str]] = None):
    """Inputs for the Deflated Sharpe Ratio: how many ideas were tried, and the spread of
    their Sharpes.

    HOW MANY TRIES. The more distinct things you tried before keeping this one, the more
    likely one cleared a Sharpe of 1.0 by luck, so the count corrects for that. Two honest
    ends are reported, because 40 near-identical settings of one strategy are not 40
    independent ideas:

    * the STRICT end (``trials``) counts every distinct version on every distinct market, over
      all strategies, this run included. A version is its ``fingerprint`` (the code of every
      ``.py`` file plus the settings that decide what it does), falling back to
      strategy + version + params for an old run with no fingerprint on record. This is the
      SAME identity ``variants.py`` uses, so the two counters never disagree. The deflated
      Sharpe (the gating number) uses this end.
    * the LENIENT end (``trials_lenient``) counts only the distinct strategies, treating all
      the settings of one strategy as a single idea.

    THE MARKET. The same version run again with other costs or more bars is NOT a new try:
    none of those are in the fingerprint and none change the market, so the strict key is
    unchanged. The same version run on ANOTHER market IS a new try, because running one idea
    on several markets and keeping the one that worked is a choice made on the results -- the
    same multiple testing as any other try. A pooled run's market is its whole list of
    symbols, a single run's market is its one symbol, and both use the identical key, so
    single and pooled runs count markets the same way. (This generalises the older pooled-only
    rule, which counted distinct lists of markets, to single-market runs too.)

    The ``--nearby`` robustness check is NOT counted: its neighbour backtests are never
    recorded as runs, so they never enter this history. One of them only counts if a user
    later runs it as a setting of its own, which records it like any other backtest.

    THE SPREAD. The Sharpe spread is read from pooled runs only for a pooled run, and from
    single-market runs only for a single run: a pooled curve is smoother than one market's,
    and mixing the two would distort both. It is converted to per-bar (the recorded Sharpe is
    annualised) and used when at least two are on record, otherwise ``deflated.py`` uses its
    documented fallback.

    WHAT ELSE IS ON RECORD counts too (``testplan.tally``): a run made with ``--no-record``, a saved
    run that is no longer in the file, and the tries a test plan registered.

    ``--trials N`` overrides both ends to ``N`` by hand, and the result says so.
    """
    runs = state.read_runs()
    this_run = {"strategy": s.name, "fingerprint": fp, "symbols": this_symbols,
                "timeframe": s.timeframe, "version": s.version,
                "params": {**(s.params or {}), **_params(args.param)},
                "pooled": pooled_symbols is not None, "code": testplan.code_id(s)}
    tr = testplan.trace()
    plans = testplan.read(tr)
    # Versions are resolved over the history AND this run together, so an old row recorded before
    # fingerprints existed folds onto this run's fingerprint when they match (see
    # variants.version_resolver); otherwise an unchanged re-run after the upgrade would count
    # twice.
    tally = testplan.tally(runs, this_run, tr, plans, s.name)
    overridden = args.trials is not None
    if overridden:
        trials = trials_lenient = max(1, args.trials)
        trials_source = "--trials (set by hand)"
    else:
        trials, trials_lenient = tally["trials"], tally["strategies"]
        trials_source = ("distinct versions on distinct markets (strict) and distinct "
                         "strategies (lenient), this run included")
        if tally["not_saved"] or tally["gone"] or tally["planned"]:
            trials_source += f": {testplan.tally_says(tally)}"
    sharpes = []
    for r in runs:
        if bool(r.get("pooled")) != (pooled_symbols is not None):
            continue
        sh = (r.get("metrics") or {}).get("sharpe")
        tf = r.get("timeframe")
        if sh is None or not tf:
            continue
        # the rate this run's Sharpe was annualised with; a run recorded before that was
        # kept used 365 days a year on every market
        bpy = r.get("bars_per_year")
        if not bpy:
            try:
                bpy = backtest.YEAR_MS / data.timeframe_ms(tf)
            except Exception:  # noqa: BLE001
                continue
        sharpes.append(sh / math.sqrt(bpy))
    trial_variance = None
    variance_source = "fallback: zero-edge dispersion 1/(T-1)"
    if len(sharpes) >= 2:
        mean = sum(sharpes) / len(sharpes)
        trial_variance = sum((x - mean) ** 2 for x in sharpes) / (len(sharpes) - 1)
        variance_source = f"{len(sharpes)} recorded {'pooled ' if pooled_symbols is not None else ''}backtest Sharpes"
    return {
        "trials": trials,
        "trials_lenient": trials_lenient,
        "trial_variance": trial_variance,
        "trials_source": trials_source,
        "variance_source": variance_source,
        "overridden": overridden,
        "this": this_run, "tally": tally, "plans": plans,
    }


def _attach_two_counts(d: dict, ti: dict) -> None:
    """Fold the two trial counts into the ``deflated`` block a run already carries.

    The block arrives with the deflated Sharpe computed from the STRICT count (the gating
    number). This adds the LENIENT probability -- the same returns corrected for only the
    distinct strategies -- and rewrites the plain ``says`` line to report both ends, so the
    page and the chat read the same honest range. The strict end stays the gating one."""
    d["trials_source"] = ti["trials_source"]
    d["variance_source"] = ti["variance_source"]
    strict_n, lenient_n = ti["trials"], ti["trials_lenient"]
    d["trials_strict"] = strict_n
    d["trials_lenient"] = lenient_n
    strict_prob = d.get("deflated_sharpe")
    if strict_prob is None or d.get("n_obs") is None:
        return  # too few bars moved to measure anything; the single says stays as it is
    bench = deflated.expected_max_sharpe(lenient_n, d["variance"])
    lenient_prob = round(deflated.probabilistic_sharpe_ratio(
        d["sharpe_per_bar"], bench, d["n_obs"], d["skew"], d["kurtosis"]), 4)
    d["deflated_sharpe_lenient"] = lenient_prob
    d["says"] = deflated.two_ended_sentence(strict_prob, lenient_prob, strict_n, lenient_n,
                                            overridden=ti["overridden"])


def _holdout_record(s, res, fp: Optional[str], args) -> dict:
    """A compact record of a ``--holdout`` run, with the one honest count that matters: how
    many distinct versions of this strategy have now looked at a held-back window overlapping
    this one. A version that looked twice is one look, so versions are counted, not runs."""
    h = res["holdout"]
    frm, to = h.get("from_ts"), h.get("to_ts")
    this_run = {"fingerprint": fp, "strategy": s.name, "version": s.version,
                "params": res["params"]}
    prior = state.read_runs(s.name)     # the history before this run is added
    overlapping = [r for r in prior if (r.get("holdout") or {}).get("from_ts") is not None
                   and r["holdout"].get("to_ts") is not None and frm is not None and to is not None
                   and frm <= r["holdout"]["to_ts"] and r["holdout"]["from_ts"] <= to]
    ident = variants.version_resolver(overlapping + [this_run])
    seen = {ident(r) for r in overlapping} | {ident(this_run)}
    n = len(seen)
    if n <= 1:
        says = "First look at this held-back window."
    else:
        says = f"{n} versions have looked at this held-back window, so it is no longer unseen."
    return {
        "pct": args.holdout, "from_ts": frm, "to_ts": to, "bars": h.get("bars"),
        "return_pct": h.get("return_pct"), "sharpe": h.get("sharpe"), "trades": h.get("trades"),
        "seen_by_versions": n, "says": says,
    }


def _pooled_requested(args) -> bool:
    return bool(getattr(args, "symbols", None) or getattr(args, "universe", None)
                or getattr(args, "all_markets", False))


def _pooled_list(args, s: spec.Strategy):
    """The markets a pooled run covers, and the named list they came from (or None)."""
    given = [x for x in ("symbols", "universe", "all_markets") if getattr(args, x, None)]
    if len(given) > 1:
        raise SystemExit("Pick one of --symbols, --universe or --all-markets.")
    if args.symbol:
        raise SystemExit("--symbol runs one market; --symbols, --universe and --all-markets run "
                         "a list. Pick one.")
    for flag, on in (("--holdout", args.holdout), ("--random-entry", args.random_entry)):
        if on:
            raise SystemExit(f"{flag} is not yet for pooled runs. Run it on one market with --symbol.")
    if args.universe:
        u = universes.get(args.universe)
        return u["symbols"], u
    if args.all_markets:
        syms = [m.upper() for m in s.markets]
        if len(syms) < 2:
            raise SystemExit(f"{s.name} lists only {len(syms)} market under markets:, and a pooled "
                             f"run needs at least two. Pass them with --symbols A,B,C.")
        return syms, None
    syms = [x.strip().upper() for x in args.symbols.split(",") if x.strip()]
    if len(set(syms)) != len(syms):
        raise SystemExit("--symbols lists a market twice.")
    return syms, None


def _backtest_pooled(args, s: spec.Strategy, cfg: dict, source: str) -> None:
    """One single-market rule over a list of markets, judged on the pooled result."""
    wanted, ulist = _pooled_list(args, s)
    if source.startswith("csv:") and "{symbol}" not in source:
        raise SystemExit("A pooled run reads one file per market: put {symbol} in the path, "
                         "e.g. csv:data/{symbol}.csv")
    charged = _costs(args, cfg, s)
    inputs_mod.require(s, source)
    candles, skipped = _history(args, source, wanted, s.timeframe)
    pooled_inputs = {}
    if s.inputs:
        for sym in list(candles):
            try:
                candles[sym], pooled_inputs[sym] = inputs_mod.attach(s, source, sym, candles[sym])
            except inputs_mod.InputsError as e:   # e.g. no perpetual of that name: skipped
                del candles[sym]
                skipped.append({"symbol": sym, "error": str(e)[:200]})
        if len(candles) < 2:
            raise SystemExit(f"only {len(candles)} market(s) have the inputs {s.name} reads, and a "
                             f"pooled run needs at least two: "
                             + "; ".join(f"{x['symbol']}: {x['error']}" for x in skipped))
    fp = fingerprint.of(s, _params(args.param))
    ti = _trial_inputs(args, s, fp, sorted(candles), pooled_symbols=list(candles))
    ti["now"] = _plan_now(args, s, cfg, source, [sorted(candles)], lambda m: charged)
    _plan_or_refuse(args, s, ti)
    funds = {sym: _funding_for(charged, sym, candles[sym], s.timeframe) for sym in candles}
    paid = {"funding_bps": args.funding_bps or 0.0, "stop_slippage_bps": charged["stop_slippage_bps"],
            "funding_by_symbol": {k: v["events"] for k, v in funds.items() if v["events"] is not None}}
    open_stops = {k: r for k in candles for r in [_open_stop_for(args, cfg, source, k, s.timeframe)] if r}
    res = pooled.run_pooled(
        s, candles, params=_params(args.param), fee_bps=charged["fee_bps"],
        slippage_bps=charged["slippage_bps"], exits=_exits(args, s, cfg), **paid,
        trials=ti["trials"], trial_variance=ti["trial_variance"], oos_gap_bars=args.oos_gap,
        wf_blocks=0 if args.no_walk_forward else args.wf_blocks, wf_min_gap_bars=args.wf_min_gap,
        max_open_positions=cfg["limits"].get("max_open_positions"),
        universe=ulist["name"] if ulist else None, skipped=skipped, open_stop_by_symbol=open_stops)
    _cost_block(res, charged, list(funds.values()))
    pooled_says = res.pop("says")
    _event_not_applied(res, s, list(candles), pooled_says)
    inputs_mod.into_result(res, inputs_mod.summary(pooled_inputs))
    if ulist:
        res["pooled"]["note"] = ulist.get("note")
        pooled_says.append(f"The {ulist['name']} list is today's members, so this backtest "
                           f"carries survivorship bias.")
        hint = ulist.get("source_hint")
        if hint and source.split(":", 1)[0] != hint:
            res.setdefault("warnings", []).append(
                f"The {ulist['name']} list is meant for {hint} data; this run used {source}.")
            pooled_says.append(res["warnings"][-1])
    nearby_fn = None
    if getattr(args, "nearby", False):
        exits_used = _exits(args, s, cfg)

        def _run_nearby(p):
            r = pooled.run_pooled(
                s, candles, params=p, fee_bps=charged["fee_bps"],
                slippage_bps=charged["slippage_bps"], exits=exits_used,
                trials=1, wf_blocks=0, **paid,
                max_open_positions=cfg["limits"].get("max_open_positions"),
                universe=ulist["name"] if ulist else None, open_stop_by_symbol=open_stops)
            return r["all"]

        def nearby_fn(res):
            return nearby.check(res["params"], res["all"], _run_nearby, cfg["rules"])
    why_few_fn = None
    if getattr(args, "why_few", False):
        def why_few_fn(res):
            block = fewtrades.analyze_pooled(
                s, candles, res.get("trades") or [],
                skipped_entries_total=res.get("skipped_entries") or 0,
                params=_params(args.param),
                slippage_bps=res["costs"].get("slippage_bps", 0.0))
            block["available"] = True
            return block
    _finish_backtest(args, s, res, cfg, source, ti, fp,
                     nearby_fn=nearby_fn, why_few_fn=why_few_fn, extra_says=pooled_says,
                     record_extra={"pooled": {
                         "sizing": "equal_capital", "universe": res["pooled"]["universe"],
                         "skipped": res["pooled"]["skipped"], "per_symbol": res["per_symbol"],
                         "breadth": res["breadth"], "n_eff": res["n_eff"]["n_eff"]}})


def _book_not_applied(res: dict, says=None) -> None:
    """A backtest cannot replay the order book check: said whenever the check is on, never
    pretended. Off adds nothing, so the output is what it always was."""
    if book_check.load()["rule"]["mode"] == "off":
        return
    res["book_check"] = {"applied": False, "says": book_check.BACKTEST_NOTE}
    res.setdefault("warnings", []).append(book_check.BACKTEST_NOTE)
    if says is not None:
        says.append(book_check.BACKTEST_NOTE)


def cmd_backtest(args) -> None:
    s = spec.get(args.name)
    cfg = state.load_config()
    if getattr(args, "plan", False):
        _use_plan(args, s)
    source = _source(args, s, cfg)
    if not s.is_universe and _pooled_requested(args):
        return _backtest_pooled(args, s, cfg, source)
    if s.is_universe and (getattr(args, "universe", None) or getattr(args, "all_markets", False)):
        raise SystemExit(f"{s.name} ranks markets against each other; give it its markets with "
                         f"--symbols A,B,C. --universe and --all-markets are for single-market rules.")
    symbol = None if s.is_universe else args.symbol or s.markets[0]
    charged = _costs(args, cfg, s, symbol)
    fp = fingerprint.of(s, _params(args.param))
    symbols = _universe_symbols(args, s) if s.is_universe else None
    this_symbols = sorted(symbols) if s.is_universe else [symbol]
    ti = _trial_inputs(args, s, fp, this_symbols)
    ti["now"] = _plan_now(args, s, cfg, source, [this_symbols], lambda m: charged)
    _plan_or_refuse(args, s, ti)
    if s.is_universe:
        candles = (_history(args, source, symbols, s.timeframe)[0] if getattr(args, "until", None) else
                   {sym: data.load(source, sym, s.timeframe, args.bars) for sym in symbols})
        funds = {sym: _funding_for(charged, sym, candles[sym], s.timeframe) for sym in candles}
        paid = {"funding_bps": args.funding_bps or 0.0,
                "funding_by_symbol": {k: v["events"] for k, v in funds.items() if v["events"] is not None} or None}
        res = backtest.run_universe(s, candles, params=_params(args.param), fee_bps=charged["fee_bps"],
                                    slippage_bps=charged["slippage_bps"], **paid,
                                    trials=ti["trials"], trial_variance=ti["trial_variance"])
        # A dynamic universe names an index; nothing resolves one to its members yet, so a
        # run over a handful of symbols must not read as a run over the whole index.
        res["universe_resolved"] = s.universe.get("kind") != "dynamic"
        _event_not_applied(res, s, symbols)
    else:
        inputs_mod.require(s, source)
        candles = _history(args, source, [symbol], s.timeframe)[0][symbol]
        candles, used_inputs = inputs_mod.attach(s, source, symbol, candles)
        funds = {symbol: _funding_for(charged, symbol, candles, s.timeframe)}
        paid = {"funding_bps": args.funding_bps or 0.0, "funding_events": funds[symbol]["events"],
                "stop_slippage_bps": charged["stop_slippage_bps"]}
        open_stop = _open_stop_for(args, cfg, source, symbol, s.timeframe)
        bt_kwargs = dict(params=_params(args.param), fee_bps=charged["fee_bps"],
                         slippage_bps=charged["slippage_bps"], exits=_exits(args, s, cfg),
                         **paid,
                         holdout_fraction=(args.holdout or 0.0) / 100.0,
                         oos_gap_bars=args.oos_gap, open_stop=open_stop)
        # the event pause (events.py) when one applies to this strategy and market; None runs
        # exactly as before
        gate = events.gate_for(s, symbol)
        res = backtest.run(s, candles, **bt_kwargs,
                           trials=ti["trials"], trial_variance=ti["trial_variance"],
                           wf_blocks=0 if args.no_walk_forward else args.wf_blocks,
                           wf_min_gap_bars=args.wf_min_gap, entry_gate=gate)
        if gate is not None:
            res["event_pause"] = {**events.rule_record(gate), **res["event_pause"]}
        if args.event_compare:
            res["event_compare"] = _event_compare(s, symbol, candles, bt_kwargs, gate)
        res["symbol"] = symbol
        inputs_mod.into_result(res, used_inputs)
    _cost_block(res, charged, list(funds.values()))
    random_entry_fn = None
    # Report-only: the random-entry baseline never touches the verdict or the pass rules.
    if getattr(args, "random_entry", None) and not s.is_universe:
        def random_entry_fn(res):
            return random_entry.baseline(
                res.get("trades") or [], candles, s.risk, s.timeframe,
                fee_bps=charged["fee_bps"], slippage_bps=charged["slippage_bps"],
                funding_bps=paid["funding_bps"], funding_events=paid["funding_events"],
                stop_slippage_bps=paid["stop_slippage_bps"], open_stop=open_stop,
                runs=args.random_entry, seed=args.random_entry_seed,
                real_return_pct=res["all"].get("return_pct"),
                real_profit_factor=res["all"].get("profit_factor"))
    nearby_fn = None
    if getattr(args, "nearby", False):
        exits_used = _exits(args, s, cfg)
        if s.is_universe:
            def _run_nearby(p):
                r = backtest.run_universe(
                    s, candles, params=p, fee_bps=charged["fee_bps"],
                    slippage_bps=charged["slippage_bps"], **paid,
                    trials=1, trial_variance=None)
                return r["all"]
        else:
            # Neighbours must reproduce exactly the run the verdict was passed on, changing only
            # one parameter: the same costs, and under --holdout the pre-holdout bars only (never
            # the held-back tail), so candles[:cut].
            nb_candles = candles
            if args.holdout:
                n = len(candles)
                cut = n - int(n * (args.holdout / 100.0))
                nb_candles = candles[:cut]

            def _run_nearby(p):
                r = backtest.run(
                    s, nb_candles, params=p, fee_bps=charged["fee_bps"],
                    slippage_bps=charged["slippage_bps"], exits=exits_used,
                    trials=1, wf_blocks=0, entry_gate=gate, open_stop=open_stop, **paid)
                return r["all"]

        def nearby_fn(res):
            return nearby.check(res["params"], res["all"], _run_nearby, cfg["rules"])
    why_few_fn = None
    if getattr(args, "why_few", False):
        if s.is_universe:
            def why_few_fn(res):
                return {"available": False,
                        "says": "The why-few-trades funnel is for a single-market rule. This "
                                "strategy ranks markets against each other, so there is no per-bar "
                                "entry signal to count. Backtest one of its markets on its own with "
                                "--symbol to use it."}
        else:
            # Count only the main part under --holdout: never the held-back tail. res["trades"]
            # already belongs to that main part, so the candle slice must match it.
            wf_candles = candles
            if args.holdout:
                n = len(candles)
                wf_candles = candles[: n - int(n * (args.holdout / 100.0))]

            def why_few_fn(res):
                block = fewtrades.analyze(
                    s, wf_candles, res.get("trades") or [], res.get("skipped_entries") or 0,
                    params=_params(args.param),
                    slippage_bps=res["costs"].get("slippage_bps", 0.0), entry_gate=gate)
                block["available"] = True
                return block
    rec, ep_says = {}, []
    if (res.get("event_pause") or {}).get("applied") is False:   # a ranked run: said, recorded
        rec["event_pause"] = res["event_pause"]
        ep_says.append(res["event_pause"]["says"])
    elif res.get("event_pause"):   # the run records that the event pause held its entries
        ep = res["event_pause"]
        rec["event_pause"] = {k: ep.get(k) for k in ("on", "kinds", "before_hours", "after_hours", "from",
                                                       "held", "held_unknown")}
        ep_says.append(
            f"Event pause on ({', '.join(ep['kinds'])}, {ep['before_hours']:g} h before, {ep['after_hours']:g} h "
            f"after): {ep['held']} entr{'y' if ep['held'] == 1 else 'ies'} held.")
    if res.get("event_compare"):
        rec["event_compare"] = {k: v for k, v in res["event_compare"].items() if k != "held_entries"}
    _finish_backtest(args, s, res, cfg, source, ti, fp,
                     random_entry_fn=random_entry_fn, nearby_fn=nearby_fn, why_few_fn=why_few_fn,
                     extra_says=ep_says + list((res.get("event_compare") or {}).get("says") or []),
                     record_extra=rec or None)


def _event_not_applied(res: dict, s, symbols, says=None) -> None:
    """Pooled and ranked-market runs do not apply the event pause: say so when it is asked for."""
    note = events.not_applied_note(s, symbols)
    if note:
        res["event_pause"] = {"applied": False, "says": note}
        res.setdefault("warnings", []).append(note)
        if says is not None:   # verdict() writes res["says"] afresh, so the caller passes its own list
            says.append(note)


_COMPARE_KEYS = ("trades", "return_pct", "max_drawdown_pct", "profit_factor", "win_rate_pct", "sharpe")


def _event_compare(s, symbol, candles, bt_kwargs, gate) -> dict:
    """The same data run with and without the event pause, report only (never recorded as runs and
    never a verdict). Without a pause in force, the suggested window on every kind is compared."""
    if gate is None:
        rule = events.effective({"on": True, "kinds": list(events.KINDS), **events.SUGGESTED, "classes": None},
                                None, symbol)
        cal = events.calendar()

        def gate(t):   # noqa: E306 - the suggested window, for this comparison only
            return events.window_at(t, rule, cal)
        gate.rule = {**rule, "from": "suggested"}
    without = backtest.run(s, candles, **bt_kwargs, wf_blocks=0, entry_gate=events.gate_for(s, symbol, probe=True))
    with_ = backtest.run(s, candles, **bt_kwargs, wf_blocks=0, entry_gate=gate)
    split = events.split_trades(without["trades"], gate.rule)
    pick = lambda m: {k: m.get(k) for k in _COMPARE_KEYS if k in m}   # noqa: E731
    held = with_["event_pause"]
    says = [f"With the event pause: {pick(with_['all']).get('trades')} trades, return "
            f"{with_['all'].get('return_pct')}%; without: {pick(without['all']).get('trades')} trades, return "
            f"{without['all'].get('return_pct')}%. {held['held']} entr{'y' if held['held'] == 1 else 'ies'} held.",
            "No trade was decided inside the window." if not split["inside"]["trades"] else
            f"The trades it would hold made {split['inside']['total_r']} R in all "
            f"(avg {split['inside']['avg_r']} R, win rate {split['inside']['win_rate_pct']}%)."]
    if held["held_unknown"]:
        cov = [c for c in events.coverage() if c["kind"] in gate.rule["kinds"]]
        says.append(f"{held['held_unknown']} of them fell where the calendar has no dates (it covers these events "
                    f"from {max(c['covered_from_day'] for c in cov)} to {min(c['covered_to_day'] for c in cov)}); "
                    f"they are held as unknown, not as events.")
    few = events.few_words(split["inside"]["trades"])
    if few:
        says.append(few)
    return {"rule": events.rule_record(gate), "with": pick(with_["all"]), "without": pick(without["all"]),
            "held": held["held"], "held_unknown": held["held_unknown"],
            "would_have_made": split["inside"], "outside": split["outside"],
            "not_covered": split["not_covered"], "small_sample": bool(few), "says": says}


def cmd_events(args) -> None:
    """The event calendar: the next scheduled releases, past ones, coverage, and a refresh from the
    official feeds (only the sources switched on in Data; nothing else reaches the network)."""
    if args.refresh:
        out = events.refresh(args.source)
        _print({**out, "says": out["says"] + ["Past dates are kept as they happened; only dates to come change."]})
        return
    kinds = args.kind or None
    out = events.listing(kinds=kinds, upcoming=0 if args.coverage else args.next,
                         past=0 if args.coverage else args.past)
    if args.coverage:
        out = {"coverage": out["coverage"], "times_by": out["times_by"], "warnings": out["warnings"],
               "says": [w["says"] for w in out["warnings"]] + [c["says"] for c in out["coverage"]]}
    _print(out)


def cmd_event_pause(args) -> None:
    """Show or change the event pause. Your agent may make it stricter; loosening it (off, fewer
    kinds, shorter hours, fewer markets) is the person's, on the dashboard page."""
    change = {}
    if args.on:
        change["on"] = True
    if args.off:
        change["on"] = False
    if args.kinds:
        change["kinds"] = args.kinds
    if args.before is not None:
        change["before_hours"] = args.before
    if args.after is not None:
        change["after_hours"] = args.after
    if args.classes:
        change["classes"] = args.classes   # "all", or a comma list such as crypto,us_equity
    if args.clear:
        st = events.clear_rule(source=state.agent_source(), page=False)
        out = {"event_pause": st, "says": f"Cleared. {st['says']}"}
    elif change:
        st = events.set_rule(change, source=state.agent_source(), page=False)
        out = {"event_pause": st, "says": f"Saved. {st['says']}"}
    else:
        st = events.status()
        out = {"event_pause": st, "says": st["says"]}
    out["now"] = events.now_status()
    _print(out)


def _finish_backtest(args, s, res, cfg, source, ti, fp,
                     random_entry_fn=None, nearby_fn=None, why_few_fn=None,
                     extra_says=(), record_extra=None) -> None:
    """Verdict, sentences, the run record and the printout: the same for every kind of run."""
    # A short, non-blocking code-check block: the same mistakes `validate` reports, shown so a
    # backtest that looks good is not trusted while the code still reaches outside. It never changes the verdict or blocks a run that worked before.
    try:
        # Static checks only here (execute=False): a backtest already runs the strategy, so there
        # is no need to run it again in a child process. This surfaces reach-outside imports and
        # the like before trusting a good-looking result.
        _cc = codecheck.check(s, execute=False)
        if _cc["errors"]:
            res["code_check"] = {"errors": _cc["errors"], "says": _cc["says"]}
    except Exception:  # noqa: BLE001 - a code-check failure must never break a backtest
        pass
    res["fingerprint"] = fp
    if res.get("deflated"):
        _attach_two_counts(res["deflated"], ti)
    res["data_source"] = source
    cfg_rules = cfg["rules"]
    res.update(backtest.verdict(res["all"], cfg_rules))
    testplan.judge(res, testplan.check(s, ti["now"], _params(args.param), ti["plans"], ti["tally"]["search"]))
    if random_entry_fn is not None:
        res["random_entry"] = random_entry_fn(res)
    # Report-only: the nearby-settings check never touches the verdict or the pass rules, and
    # its neighbour backtests are NOT recorded as runs and are NOT counted as tried variants
    # (a neighbour is never chosen, only measured for robustness).
    if nearby_fn is not None:
        res["nearby"] = nearby_fn(res)
    # Report-only: the why-few funnel never touches the verdict, the pass rules or the tries
    # counted, and runs no recorded extra backtest.
    if why_few_fn is not None:
        res["why_few"] = why_few_fn(res)
    res["says"].append(res["costs"]["says"])
    res["says"].append(costs_mod.took_says(res["costs"]))
    if res["costs"]["funding"]["assumed"]:
        res.setdefault("warnings", []).append(res["costs"]["funding"]["says"])
    if res["costs"].get("open_stop"):
        res["says"].append(res["costs"]["open_stop"]["says"])
    if res["costs"]["assumed"]:
        res.setdefault("warnings", []).append(res["costs"]["says"])
    res["says"].extend(extra_says)
    _book_not_applied(res, res["says"])
    note = backtest.funding_note(res)
    if note:
        res["says"].append(note)
    if res.get("deflated", {}).get("says"):
        res["says"].append(res["deflated"]["says"])
    res["rules"] = dict(cfg_rules)
    res["rules_chosen_by_you"] = not state.rules_are_default()
    # Read before this run is saved: was "Wrong if" written before the first test, or after it?
    against_when = case_against.timing(s.case_against, state.read_runs(s.name))
    # Held-back data honesty: record that --holdout was used, with its window and result, and
    # say how many distinct versions of this strategy have now looked at an overlapping
    # held-back window. A second look by the same version is not a new look, so versions are
    # counted, not runs. No blocking and no sealed exam -- only an honest count.
    holdout_rec = _holdout_record(s, res, fp, args) if res.get("holdout") else None
    if holdout_rec:
        res["holdout"]["seen_by_versions"] = holdout_rec["seen_by_versions"]
        res["holdout"]["seen_says"] = holdout_rec["says"]
        res["says"].append(holdout_rec["says"])
    # A compact copy of the two-count deflated figures, so the page reads the same numbers the
    # chat printed without recomputing them.
    deflated_rec = None
    if res.get("deflated"):
        dd = res["deflated"]
        deflated_rec = {k: dd.get(k) for k in (
            "deflated_sharpe", "deflated_sharpe_lenient", "trials", "trials_strict",
            "trials_lenient", "trials_source", "variance_source", "says")}
    if not args.no_record:
        run = state.record_run(
            s.name,
            symbols=res.get("symbols") or [res.get("symbol")],
            timeframe=s.timeframe, params=res["params"], bars=res["bars"], costs=res["costs"],
            metrics=res["all"], out_of_sample=res["out_of_sample"],
            # the exact version of the strategy this run tested (see fingerprint.py); the trial
            # count and the variant count both read it, so old runs and new ones stay comparable
            fingerprint=fp,
            # the two-count luck figures, and the held-back window if --holdout was used
            deflated=deflated_rec,
            **({"holdout": holdout_rec} if holdout_rec else {}),
            # report-only edge checks, kept with the run so the page reads them back
            break_even=res.get("break_even"), buy_and_hold=res.get("buy_and_hold"),
            bad_luck=res.get("bad_luck"),
            # already downsampled to 240 points by the backtester. Comparing two tries is
            # the point of keeping a history, and two numbers without their curves is a
            # table, not a comparison.
            equity_curve=res["equity_curve"],
            # The detail page is a trade list or it is a table of five numbers. Kept here
            # rather than re-run on demand: a re-run reads today's candles, which is a
            # different test from the one the verdict was passed on.
            trades=res.get("trades"), from_ts=res.get("from_ts"), to_ts=res.get("to_ts"),
            skipped_entries=res.get("skipped_entries"), version=s.version,
            bars_per_year=res.get("bars_per_year"),
            verdict=res["verdict"], missed=res["missed"], says=res["says"],
            rules=dict(cfg_rules), data_source=source, exits=res.get("exits"),
            walk_forward=res.get("walk_forward"),
            **({"wrong_if": s.case_against["wrong_if"]} if against_when else {}),
            changed_from_previous=list(args.changed or []),
            # only when --nearby ran, so a run saved without it is byte-for-byte as before
            **({"nearby": res["nearby"]} if res.get("nearby") else {}),
            # likewise for --random-entry, which the sceptic check reads back, and for --why-few
            **({"random_entry": res["random_entry"]} if res.get("random_entry") else {}),
            **({"why_few": res["why_few"]} if res.get("why_few") else {}),
            **({"inputs": res["inputs"]} if res.get("inputs") else {}),
            code=ti["this"]["code"],   # the rules without their settings: a copy under another name shares it
            **({"test_plan": res["test_plan"]} if res.get("test_plan") else {}),
            **({"until": args.until} if getattr(args, "until", None) else {}),
            **(record_extra or {}),
        )
        res["run"] = run["n"]
        if s.news_check and res["verdict"] == "pass" and "paper" in s.news_check["before"] and res.get("symbol"):
            res["next"] = (f"This strategy asks for a news check before paper. Look at the news, then record it: "
                           f"opentradingagents news-check {s.name} --symbol {res['symbol']}")
        _sc = sceptic.load()["rule"]
        if _sc["mode"] != "off" and res["verdict"] == "pass" and res.get("symbol"):   # off: output as before
            res["sceptic"] = (f"The sceptic check is {_sc['mode']}"
                              + (f" (held before {' and '.join(_sc['before'])})" if _sc["mode"] == "required" else "")
                              + f". Ask a different agent, session or person to run: opentradingagents sceptic "
                                f"brief {s.name} --symbol {res['symbol']}")
        # Record the backtest as an agent action too, so the dashboard's Agents feed can show it
        # with the acting agent's attribution. No keys, secrets, account or wallet ids: only the
        # strategy, market and the numbers.
        _m = res.get("all") or {}
        _oos = res.get("out_of_sample") or {}
        _costs = res.get("costs") or {}
        state.journal("backtest", **state.agent_tags(), strategy=s.name,
                      symbol=res.get("symbol"), symbols=res.get("symbols"),
                      timeframe=s.timeframe, data_source=source, bars=res.get("bars"),
                      fee_bps=_costs.get("fee_bps"), slippage_bps=_costs.get("slippage_bps"),
                      verdict=res.get("verdict"),
                      return_pct=_m.get("return_pct"), max_drawdown_pct=_m.get("max_drawdown_pct"),
                      oos_return_pct=_oos.get("return_pct"), oos_trades=_oos.get("trades"),
                      run=run["n"], fingerprint=fp, code=ti["this"]["code"])
    else:   # not in the history, but a result was seen: it still counts as a try
        state.journal("test_not_saved", **state.agent_tags(), strategy=s.name,
                      **{"try": {k: ti["this"][k] for k in ("strategy", "symbols", "timeframe", "fingerprint", "code")}})
    # The nearby sentence is for THIS run's output, not the saved run: the shared report reads a
    # run's recorded `says`, and nothing from the robustness check (it can name a parameter, e.g.
    # the weakest one) belongs in a share. So it is added to the printed says only here, after the
    # run was recorded without it. The full result still rides under res["nearby"] for the page.
    if res.get("nearby", {}).get("says"):
        res["says"].append(res["nearby"]["says"])
    # Printed only, for the same reason: it quotes the user's own notes on the idea.
    if against_when:
        res["case_against"] = {**s.case_against, "written": against_when}
        res["says"].append(case_against.says(s.case_against, against_when))
    # The why-few funnel's sentence is for THIS printout only, not the saved run's says (same
    # reasoning as the nearby sentence above). When the funnel was NOT asked for but the run
    # missed the trade-count rule on a single market, name the flag in one sentence instead of
    # building the funnel by default: measured, it makes the backtest clearly slower, so it
    # is opt-in. A rank-strategy run has no such funnel, so it is never pointed at the flag.
    if res.get("why_few", {}).get("says"):
        res["says"].append(res["why_few"]["says"])
    elif (not res.get("why_few") and "trades_min" in (res.get("missed") or [])
          and not s.is_universe):
        res["says"].append(f"To see where the candles went instead of guessing at a filter, run "
                            f"this backtest again with --why-few.")
    # How many distinct variants (params + code version + market/timeframe) have been tried,
    # and -- on a pass that was the best of many -- a plain caution that it is weaker evidence.
    # Computed even with --no-record, from the history plus this run, so the warning still
    # shows when nothing was saved.
    this_run = run if not args.no_record else {
        "fingerprint": fp,
        "params": res["params"], "version": res["version"], "timeframe": res["timeframe"],
        "symbols": res.get("symbols") or ([res["symbol"]] if res.get("symbol") else []),
        "verdict": res["verdict"],
    }
    all_runs = state.read_runs(s.name) + ([] if not args.no_record else [this_run])
    res["variants"] = variants.for_run(all_runs, this_run)
    # A small, report-only losing-streak block when there are enough trades: how long a run of
    # losses in a row is normal from this backtest, and what the long end costs at the risk
    # limit. It never touches the verdict or the pass rules.
    _rr = floor_odds.trade_r_multiples(losing_streak.in_time_order(res.get("trades")))
    if len(_rr) >= losing_streak.MIN_TRADES:
        res["losing_streak"] = losing_streak.streak_report(
            r_multiples=_rr, source="backtest",
            risk_per_trade_usd=(cfg.get("limits") or {}).get("max_risk_per_trade_usd"))
    if args.write:
        (s.path / "backtest.json").write_text(
            json.dumps({k: v for k, v in res.items() if k not in ("trades", "equity_curve")}, indent=2) + "\n")
    res.pop("equity_curve")
    if not args.trades:
        res.pop("trades")
    _print(res)


def _book_target(args):
    conn = None
    if getattr(args, "connection", None):
        conn = trader.Trader(state.load_config()).connections().get(args.connection)
        if conn is None:
            raise ValueError(f"no connection called {args.connection!r}")
    return book_check.resolve(args.symbol, getattr(args, "source", None), conn)


def cmd_book(args) -> None:
    """One read of a market's order book: spread, depth and the cost of filling your order now."""
    src, market = _book_target(args)
    _print(book_check.book_view(src, market, args.order_usd or [100.0]))


_BOOK_FLAGS = {"max_cost_bps": "max_cost_bps", "max_cost_share": "max_cost_share_of_risk",
               "max_cost_usd": "max_cost_usd", "spread_multiple": "spread_multiple",
               "max_spread_bps": "max_spread_bps", "depth_band_bps": "depth_band_bps",
               "min_depth_multiple": "min_depth_multiple", "unreadable": "unreadable",
               "timeout": "timeout_s", "mode": "mode"}


def cmd_book_check(args) -> None:
    """Show or change the book check. An agent may only make it stricter; loosening it is the
    user's step, on the dashboard page."""
    change = {key: getattr(args, flag) for flag, key in _BOOK_FLAGS.items() if getattr(args, flag) is not None}
    if args.no_cost_usd:
        change["max_cost_usd"] = None
    if change:
        st = book_check.set_rule(change, source=state.agent_source(), page=False)
        out = {"book_check": st, "says": f"Saved. {st['says']}"}
    else:
        st = book_check.status()
        out = {"book_check": st, "says": st["says"]}
    if args.history:
        out["history"] = book_check.history()
    if args.now:
        if not args.symbol:
            raise ValueError("--now needs --symbol, e.g. --symbol BTC --order-usd 35")
        src, market = _book_target(args)
        rule = book_check.load()["rule"]
        trial = rule if rule["mode"] != "off" else {**rule, "mode": "block"}
        lk = {"rule": trial, "symbol": args.symbol, "at": time.monotonic(), "src": (src, market),
              "book": None, "error": None}
        try:
            bk = book_check.orderbook.read(src, market, timeout_s=trial["timeout_s"])
            if bk.get("stale"):
                lk["error"] = f"the book looks stale: {bk.get('stale_why')}"
            else:
                lk["book"] = bk
        except book_check.orderbook.BookUnreadable as e:
            lk["error"] = str(e)
        lk["at"] = time.monotonic()
        usd = (args.order_usd or [100.0])[0]
        mid = book_check.orderbook.mid(lk["book"]) if lk["book"] else None
        order = {"side": args.side, "qty": (usd / mid) if mid else 0.0, "risk_usd": args.risk_usd}
        j = book_check.judge(lk, order)
        out["now"] = {"action": j["action"], "says": j["says"], "detail": j["detail"],
                      "as_mode": trial["mode"] + (" (the check is off: this is what block would do)"
                                                  if rule["mode"] == "off" else "")}
    _print(out)


def cmd_book_record(args) -> None:
    """The book recorder: on, off, which markets, status and size on disk."""
    act = args.action
    if act == "status":
        st = book_record.status()
        _print({"book_record": st, "says": st["says"]})
        return
    if act == "size":
        st = book_record.status()
        est = book_record.size_estimate(args.estimate_markets or max(len(st["markets_now"]), 1), st["every_minutes"])
        _print({"size_mb": st["size_mb"], "size_cap_mb": st["size_cap_mb"], "warning": st["size_warning"],
                "retention_months": st["keep_months"], "estimate": est,
                "says": (f"The recorder uses {st['size_mb']:.2f} MB of its {st['size_cap_mb']:g} MB cap. "
                         f"About {est['mb_per_year']:g} MB a year for {est['markets']} markets, month files kept "
                         f"{st['keep_months']} months.")})
        return
    change = {}
    if act in ("on", "off"):
        change["on"] = act == "on"
    if act == "markets":
        if args.strategies and args.names:
            raise ValueError("either name the markets or say --strategies, not both")
        if not args.strategies and not args.names:
            raise ValueError("name the markets, e.g. book-record markets phoenix:BTC phoenix:ETH, or say --strategies")
        change["markets"] = None if args.strategies else list(args.names)
    for flag, key in (("cap", "cap"), ("every", "every_minutes"), ("size_cap_mb", "size_cap_mb"),
                      ("keep_months", "keep_months")):
        if getattr(args, flag) is not None:
            change[key] = getattr(args, flag)
    st = book_record.set_rule(change, source=state.agent_source())
    _print({"book_record": st, "says": f"Saved. {st['says']}"})


def cmd_late_signals(args) -> None:
    """Show or set what happens to an entry signal missed while the app was off: enter (the default),
    ask or skip. An agent may make it stricter after the user's yes; looser is the user's step on the page."""
    if args.set:
        st = late_signal.set_choice(args.set, source=state.agent_source(), model=state.agent_model())
        _print({"late_signal": st, "says": f"Saved. {st['says']}"})
    else:
        st = late_signal.status()
        _print({"late_signal": st, "says": st["says"]})


def _sceptic_facts(s, symbol: str, args) -> dict:
    """The facts with reruns, unless --no-reruns. The reruns are never recorded as runs."""
    cfg = state.load_config()
    rerun, why = None, "asked for none (--no-reruns)"
    if not getattr(args, "no_reruns", False):
        run, _ = sceptic.main_run(state.read_runs(s.name), symbol, s.timeframe)
        if run is not None:
            try:
                rerun, why = sceptic.make_rerun(s, run, cfg)
            except (ValueError, RuntimeError, OSError) as e:
                rerun, why = None, f"the run's prices could not be read ({type(e).__name__})"
    f = sceptic.facts(s, symbol, rerun=rerun, rerun_why=why, cfg=cfg,
                      max_seconds=getattr(args, "max_seconds", None) or sceptic.MAX_SECONDS)
    if f.get("run"):
        sceptic.save_facts(f)
    return f


def cmd_sceptic(args) -> None:
    """The sceptic check: facts, a brief for a different reviewer, its verdict, where it stands, and the
    setting. Off by default; your agent may make the setting stricter, never looser."""
    act = args.action
    if act == "setting":
        change = {}
        if args.mode:
            change["mode"] = args.mode
        if args.before:
            change["before"] = args.before
        st = sceptic.set_rule(change, source=state.agent_source(), page=False) if change else sceptic.setting_status()
        _print({"setting": st, "says": ("Saved. " if change else "") + st["says"]})
        return
    if act == "status" and not args.name:
        rows = sceptic.rows()
        st = sceptic.setting_status()
        _print({"setting": st, "rows": rows, "says": st["says"]})
        return
    if not args.name or not args.symbol:
        raise SystemExit(f"sceptic {act} needs a strategy and --symbol, e.g. sceptic {act} my-strategy --symbol BTCUSDT")
    s, symbol = spec.get(args.name), args.symbol.upper()
    if act == "facts":
        f = _sceptic_facts(s, symbol, args)
        _print({**f, "says": f["says"] + [f["not_luck"]]})
    elif act == "brief":
        old = sceptic.saved_facts(s.name, symbol)
        fresh = sceptic.facts(s, symbol)
        use = old if (old and old.get("fingerprint") == fresh.get("fingerprint")
                      and (old.get("run") or {}).get("n") == (fresh.get("run") or {}).get("n")
                      and not args.no_reruns) else None
        b = sceptic.brief(s, symbol, use or _sceptic_facts(s, symbol, args))
        _print({**b, "says": "Hand this to a different agent, session or person. They record their verdict "
                             "with: " + b["record"]})
    elif act == "record":
        rec = sceptic.record(s, symbol, args.verdict, args.reason or [], args.next_test or "",
                             reviewer=args.reviewer, reviewer_model=args.reviewer_model,
                             wrong_if_met=args.wrong_if_met)
        st = sceptic.status(s.name, symbol, rec["fingerprint"])
        _print({"untrusted": sceptic.UNTRUSTED, "recorded": rec, "status": st,
                "says": " ".join([f"Recorded: {rec['verdict']}."] + rec["warnings"] + [st["says"]])})
    else:
        fp = sceptic.files_fingerprint(s)
        st = {step: sceptic.status(s.name, symbol, fp, step) for step in sceptic.STEPS}
        _print({"untrusted": sceptic.UNTRUSTED, "status": st, "history": sceptic.read(s.name, symbol)[-5:],
                "says": st["paper"]["says"] if st["paper"]["applies"] or not st["live"]["applies"]
                else st["live"]["says"]})


def cmd_test_plan(args) -> None:
    """The test plan: lock one before the first backtest, show where a strategy stands, or the
    setting. An agent may make the setting stricter; looser is the user's step on the page."""
    if args.action == "setting":
        st = testplan.set_mode(args.mode, state.agent_source()) if args.mode else testplan.setting()
        _print({"setting": st, "says": ("Saved. " if args.mode else "") + st["says"]})
        return
    if not args.name:
        raise ValueError(f"test-plan {args.action} needs the name of a strategy")
    s = spec.get(args.name)
    if args.action == "show":
        _print(testplan.show(s))
        return
    cfg = state.load_config()
    source = _source(args, s, cfg)
    typed = list(dict.fromkeys(x.upper() for x in args.symbol or []))
    if s.is_universe:
        markets, solo = [sorted(_universe_symbols(args, s))], False
    elif _pooled_requested(args):
        markets, solo = [sorted(_pooled_list(args, s)[0])], False
    else:
        markets, solo = [[m] for m in typed or [s.markets[0]]], True
    flags = {**{k: getattr(args, k) for k in PLAN_FLAGS}, "symbol": [m[0] for m in markets] if solo else None}
    terms = _plan_now(args, s, cfg, source, markets, lambda m: _costs(args, cfg, s, m[0] if solo else None))
    tries = {}
    for t in args.tries or []:
        k, _, vals = t.partition("=")
        tries[k.strip()] = [_params([f"v={v.strip()}"])["v"] for v in vals.split(",") if v.strip()]
    plan = testplan.lock(s, terms, tries, flags, args.why, args.idea, args.wrong_if, args.change)
    says = f"Locked plan {plan['id']}: {testplan.tries_word(plan['planned'])} planned."
    if testplan.needs_yes(plan):
        says += (f" {testplan.tries_word(plan['seen']).capitalize()} already had a result, so its runs read changed "
                 f"after seeing results.")
        if testplan.setting()["mode"] == "required":
            says += " They cannot pass until the user says yes to it on the strategy's page in the dashboard."
    _print({"plan": {k: v for k, v in plan.items() if k not in ("keys", "flags")}, "says": says,
            "next": f"opentradingagents backtest {s.name} --plan"
                    + (f" --symbol {markets[0][0]}" if len(markets) > 1 else "")
                    + "".join(f" --param {k}={v[0]}" for k, v in tries.items())})


def cmd_promote(args) -> None:
    """Move a strategy a step along: on to paper, or on to real money at one venue."""
    if args.to == "paper":
        res = deployments.send_to_paper(args.name, args.symbol, tags=state.agent_tags())
    else:
        if not args.venue:
            raise SystemExit("--venue is needed for real money: which exchange or broker it trades on")
        if args.approval == "auto" and not args.confirm_auto:
            _refuse_unconfirmed_auto(args.venue)   # --anyway skips the paper check, never this
        ready = paper.check_ready(args.name, args.symbol, state.load_config(), args.anyway, venue=args.venue)
        res = deployments.go_live(args.name, args.symbol, args.venue, args.account, args.approval,
                                  switch_off=_pairs(args.switch_off) or None,
                                  tags=state.agent_tags(), checked=ready["track"].get("fingerprint"))
    st = versions.status(res)
    _print({"promoted": res, "running": deployments.for_strategy(args.name, args.symbol), "version": st,
            **deployments.auto_code(args.name),
            "says": (f"It runs version {st['short']}, the rules it was "
                     + ("tested on paper with" if args.to == "live" else "started with")
                     + ". An edit to its files reaches it only when the user switches it "
                       "(opentradingagents version-switch)."
                     + (" " + st["says"] if st.get("edited") else ""))})


def _names(text: Optional[str]) -> Optional[List[str]]:
    return None if text is None else [x.strip() for x in text.split(",") if x.strip()]


def cmd_auto_ideas(args) -> None:
    """Auto ideas from the command line, after the person's yes in the chat. The runs are the dashboard's:
    this writes the settings, and a dashboard that is open follows within seconds."""
    act, src = args.action, state.agent_source()
    if args.learned:
        _print(auto_ideas.what_is_known())
        return
    if args.blocks is not None:
        auto_ideas.make_view()
        _print(auto_ideas.find_blocks(args.blocks, args.kind, args.limit))
        return
    if act == "how":
        _print({**auto_ideas.HOW, "says": "The steps of a run, and what each part of the dashboard teaches the next idea."})
        return
    if act in ("show", "list"):
        auto_ideas.make_view()      # how the trials stand now
    if act == "show":
        if not str(args.target or "").isdigit():
            raise SystemExit("Say which idea: opentradingagents auto-ideas show NUMBER (the numbers are in auto-ideas list)")
        _print(auto_ideas.one(int(args.target), prompt=args.prompt))
        return
    if act == "lesson":
        if not (args.target and args.act):
            raise SystemExit("Say which lesson and what to do: opentradingagents auto-ideas lesson ID --act edit|mute|unmute|delete "
                             "[--text \"...\"]. The ids are in auto-ideas --learned")
        _print(auto_ideas.lesson(args.target, args.act, args.text, src))
        return
    if act == "first-run":
        _first_run(args, src)
        return
    if args.target is not None:
        raise SystemExit(f"auto-ideas {act} takes nothing after it")
    if act == "list":
        got = auto_ideas.listing(args.before_number, args.limit)
        keep = ("number", "name", "asset", "market", "text", "result", "state", "reason", "cause", "learned", "on_paper", "paper_note", "model")
        _print({"ideas": [{k: r[k] for k in keep} for r in got["ideas"]], "more": got["more"],
                "says": "opentradingagents auto-ideas show NUMBER gives one idea in full."})
        return
    if act in ("on", "off"):
        auto_ideas.set_settings({"on": act == "on"}, src)
    elif act in ("pause", "resume"):
        auto_ideas.set_settings({"paused": act == "pause"}, src)
    elif act == "run":
        if not auto_ideas.dashboard_runs():
            raise SystemExit("The dashboard is not running, and it does the runs. Open it first: opentradingagents dashboard")
        auto_ideas.ask_now(src, seed=args.seed)
    elif act == "settings":
        bar = {k: getattr(args, k) for k in auto_ideas.BAR if getattr(args, k) is not None}
        mine = {k: v for k, v in (("families", _names(args.families)), ("reasons", _names(args.reasons)), ("tools", _names(args.tools)),
                                  ("data", _names(args.data)), ("markets", _names(args.only_markets)),
                                  ("hold", None if args.hold is None else "" if args.hold == "any" else args.hold),
                                  ("text", args.words)) if v is not None}
        learn = {**{k: True for k in _names(args.learn_from) or []}, **{k: False for k in _names(args.not_from) or []}}
        new = {**{k: v for k, v in (("every_hours", args.every), ("max_per_day", args.max_per_day), ("model", args.model),
                                    ("markets", args.markets.split(",") if args.markets else None),
                                    ("to_paper", None if args.to_paper is None else args.to_paper == "on"), ("who", args.who),
                                    ("mix", args.mix), ("blocks_max", args.blocks_max), ("side", args.side),
                                    ("test_markets", args.test_markets), ("second_build", None if args.second_build is None else args.second_build == "on"))
                  if v is not None},
               **({"account": args.account or None} if args.account is not None else {}),
               **({"mine": mine} if mine else {}), **({"learn_from": learn} if learn else {}), **({"bar": bar} if bar else {})}
        if args.before is not None:
            auto_ideas.set_before(args.before, src)
        if new:
            auto_ideas.set_settings(new, src)
    auto_ideas.make_view()        # a page reads what is stored; a command works it out, and stores it for the page too
    st = auto_ideas.status()
    out = {k: st[k] for k in ("state", "says", "goal", "settings", "agent", "now", "next_at", "next_asset", "tally", "counts", "trial",
                              "example", "nothing_fits", "second_build", "today_left", "problem")}
    if st["last"]:
        out["last"] = {k: st["last"][k] for k in ("number", "name", "result", "state", "reason", "cause", "learned", "on_paper")}
    if act == "run":
        out["says"] = "Asked. The dashboard starts it within a few seconds."
    elif st["settings"]["on"] and not auto_ideas.dashboard_runs():
        out["dashboard"] = "The dashboard is not running. Auto ideas only runs while it is open."
    _print(out)


def cmd_news_check(args) -> None:
    """The news check of one strategy and market: what to look for, or what was found.

    Without --result it prints the question and the backtest to weigh the news against. With it,
    it records the check, and on a yes before paper starts paper when this market passed."""
    s, symbol = spec.get(args.name), args.symbol.upper()
    if not s.news_check:
        raise SystemExit(f"{s.name} has no news check. Add `news_check: true` to its strategy.md to switch it on.")
    on_paper = any(d["mode"] == "paper" for d in deployments.for_strategy(s.name, symbol))
    step = args.step or ("live" if on_paper else "paper")
    if not args.result:
        _print({"status": newsgate.status(s.news_check, s.name, symbol, step),
                "brief": newsgate.brief(s, symbol, step),
                "history": newsgate.read(s.name, symbol, step)[-5:]})
        return
    run = newsgate.run_behind(state.read_runs(s.name), symbol)
    rec = newsgate.record(s.news_check, s.name, symbol, step, args.result, args.decision, args.reason or "",
                          [newsgate.parse_source(x) for x in args.source or []], args.recheck_hours,
                          run, state.agent_tags())
    st = newsgate.status(s.news_check, s.name, symbol, step)
    out = {"recorded": rec, "status": st}
    if (rec.get("confirm") or {}).get("confirmed") is False:
        out["missing"] = (f"Not confirmed. Missing: {rec['confirm']['missing']}. "
                          + ("The user sees it marked as not confirmed." if st["state"] == "waiting_user" else
                             "Look for it; with it a later check may reject."))
    if st["ok"] and step == "paper" and not on_paper:
        if args.no_start:
            out["next"] = f"opentradingagents promote {s.name} --symbol {symbol}"
        elif newsgate.tested_and_passed(run, symbol):
            try:
                out["promoted"] = deployments.send_to_paper(s.name, symbol, tags=state.agent_tags())
            except sceptic.Hold as e:   # the news is done; the sceptic check still holds paper
                out["next"] = str(e)
        else:
            out["next"] = (f"Paper was not started: {s.name} has no backtest on {symbol} that passed your rules. "
                           f"To run it anyway: opentradingagents promote {s.name} --symbol {symbol}")
    elif st["ok"] and step == "live":
        out["next"] = "The news check is done. Going live is still the user's own decision."
    elif st["state"] == "waiting_user":
        out["next"] = "Tell the user what you found. They answer in the dashboard."
    _print(out)


def _first_run(args, src: str) -> None:
    """The first ideas of Auto ideas, 5 one after the other. A start needs the person's yes in the chat (``--yes``)."""
    what = args.target
    if what not in (None, "start", "stop", "more", "not-now"):
        raise SystemExit("Say start, stop, more or not-now after first-run, or nothing to see how far it is")
    if what == "start" and not args.yes:
        said, n = first_run.look(), first_run.would_run()
        _print({"started": False, "ready": not said, "problem": said, "count": n, "cost": first_run.cost(n),
                "also": "Somebody with no strategy yet also gets one simple example on paper to watch: a moving average cross on BTCUSDT.",
                "says": said or "Ask the user first. After their yes: opentradingagents auto-ideas first-run start --yes"})
        return
    if what in ("start", "more") and not auto_ideas.dashboard_runs():
        raise SystemExit("The dashboard is not running, and it does the runs. Open it first: opentradingagents dashboard")
    if what:
        first_run.act(what.replace("-", "_"), src, args.over_limit)
    elif args.over_limit or args.yes:
        raise SystemExit("--yes goes with first-run start, --over-limit with first-run more")
    else:
        first_run.look()        # so the offer says whether it can run here
    st = auto_ideas.status()
    out = {k: st[k] for k in ("first_run", "first_offer", "example", "state", "today_left", "next_at")}
    ids = (st["first_run"] or {}).get("ids") or []
    rows = {r["id"]: r for r in auto_ideas.ideas() if r["id"] in ids}
    out["ideas"] = [{k: r[k] for k in ("number", "name", "result", "state", "reason", "on_paper")}
                    for r in auto_ideas._shown([rows[i] for i in ids if i in rows])]
    out["says"] = (st["first_run"]["says"] if st["first_run"] else "The first ideas were not started." if st["first_offer"] else
                   "Auto ideas was used here before, so there is no first run.")
    if what == "not-now":
        out["says"] = "Noted. Start it any time: opentradingagents auto-ideas first-run start"
    if (st["first_run"] or {}).get("state") in first_run.ACTIVE and not auto_ideas.dashboard_runs():
        out["dashboard"] = "The dashboard is not running. The first ideas go on when it is open."
    _print(out)


def cmd_goal(args) -> None:
    """How much to make and how much can still be lost on an account. The amount to make is set after the
    person's yes; what can be lost is that account's own limit and is never changed here."""
    if args.make is not None and args.clear:
        raise SystemExit("Give --make or --clear, not both.")
    if args.make is not None or args.clear:
        got = auto_ideas.set_goal(args.connection, None if args.clear else args.make, state.agent_source())
        _print({"goal": got, "says": "Saved. " + str(got.get("says") or "")})
        return
    got = auto_ideas.goal_now(args.connection)
    _print({"goal": got, "says": got.get("says"),
            "next": "opentradingagents goal --make DOLLARS [--connection NAME] sets how much to make; --clear just grows"})


def cmd_idea_test(args) -> None:
    """Put one strategy before the judge of Auto ideas: several markets together, with costs, against the goal. The newest six months
    stay sealed. It starts nothing, and it counts as a try."""
    s, cfg = spec.get(args.name), state.load_config()
    if s.is_universe:
        raise SystemExit(f"{s.name} ranks markets against each other. The judge tests a rule for one market on several.")
    markets = [m.upper() for m in _names(args.symbols) or s.markets]
    # on record before the result: a test that is not saved is a try all the same, and one list of markets is one
    state.journal("test_not_saved", **state.agent_tags(), strategy=s.name,
                  **{"try": {"strategy": s.name, "symbols": sorted(markets), "timeframe": s.timeframe,
                             "fingerprint": fingerprint.of(s), "code": testplan.code_id(s)}})
    _print(auto_ideas.test_one(s.name, markets, args.data or s.data or cfg["data"]["source"], s.timeframe, args.bars, args.connection))


def cmd_second_build(args) -> None:
    """Build a strategy once more from its words only and compare the two, after the person's yes (``--yes``). It informs and changes
    nothing: no verdict, no paper, no trade, and the second build is never a strategy that can run."""
    if args.stop:
        second_build.stop()
        _print({"says": "Stopped."})
        return
    if not args.name:
        raise SystemExit("Say which strategy: opentradingagents second-build NAME [--symbol X] [--yes]")
    symbol = args.symbol.upper() if args.symbol else None
    if args.show or args.code or args.prompt:
        got = second_build.of(args.name)
        if got["last"] and (args.code or args.prompt):
            full = second_build.one(got["last"]["id"], prompt=args.prompt)
            got["last"] = full if args.code else {k: v for k, v in full.items() if k != "code"}
        _print({k: v for k, v in got.items() if k != "records"})
        return
    s = second_build.ready(args.name, symbol)
    if not args.yes:
        told, left = second_build.facts(s)
        _print({"started": False, "cost": second_build.COST, "sends": told, "left_out": left, "last": second_build.of(s.name)["last"],
                "says": "Ask the user first. After their yes: opentradingagents second-build " + s.name + (f" --symbol {symbol}" if symbol else "") + " --yes"})
        return
    second_build.by_command(s.name, symbol, state.agent_source())
    got = second_build.of(s.name)["last"]
    _print({**got, "says": f"{got['verdict']}. {got['says']}"})


def cmd_news_sources(args) -> None:
    """The two-source rule of the news check: is it on, what counts as a source, and the official list.
    Your agent may make it stricter; back to one source, or a new official site, is the person's choice."""
    if args.check:
        _print({"confirm": news_sources.confirm([newsgate.parse_source(x) for x in args.check]),
                "says": news_sources.CANNOT_JUDGE})
        return
    change = {}
    if args.two:
        change["min_sources"] = 2
    if args.remove_official:
        cur = news_sources.load()["rule"]["official"]
        drop = [news_sources.clean_site(d) for d in args.remove_official]
        missing = [d for d in drop if d not in cur]
        if missing:
            raise ValueError(f"{', '.join(missing)} is not on the official list. On it now: {', '.join(cur) or 'none'}.")
        change["official"] = [d for d in cur if d not in drop]
    st = news_sources.set_rule(change, source=state.agent_source()) if change else news_sources.status()
    _print({"news_sources": st, "says": ("Saved. " if change else "") + st["says"]})


def cmd_news_checks(args) -> None:
    """Every news check on record, newest first, and what the held back ones would have done."""
    rows = newsgate.read(args.name)
    out = {"checks": rows[::-1][:args.last]}
    if args.held_back:
        out["held_back"] = [r for r in newsgate.held_back(state.load_config())
                            if args.name is None or r["strategy"] == args.name]
    _print(out)


def cmd_sources(args) -> None:
    """The data sources: list them, or switch an outside one on or off, give it a contact, or test
    it. Prices sources are built in and cannot be switched off here."""
    if args.test:
        _print(sources.test(args.test))
        return
    if args.on:
        _print(sources.change(args.on, on=True, contact=args.contact, says=args.says or "cli",
                               by=state.agent_source()))
        return
    if args.off:
        _print(sources.change(args.off, on=False, says=args.says or "cli", by=state.agent_source()))
        return
    if args.contact:
        raise SystemExit("--contact goes with --on, e.g. sources --on sec-edgar --contact you@example.com")
    _print(sources.list_sources())


def cmd_filings(args) -> None:
    """Recent SEC filings for a US stock, in plain words, with acceptance time in UTC and a link.
    The SEC EDGAR source must be on and have a contact (set it under Data or `sources --on`)."""
    if not sources.is_on(sec_edgar.SOURCE):
        raise SystemExit("SEC EDGAR is off. Switch it on: opentradingagents sources --on sec-edgar --contact you@example.com")
    contact = sources.contact_of(sec_edgar.SOURCE)
    if not contact:
        raise SystemExit("SEC EDGAR needs a contact: opentradingagents sources --on sec-edgar --contact you@example.com")
    _print(sec_edgar.recent_filings(args.symbol, contact, args.days, cli=True))


def left_words(seconds: int) -> str:
    return f"about {max(1, round(seconds / 60))} min left" if seconds >= 60 else "under a minute left"


def _screen_progress():
    """Progress of a screen on stderr, so the answer on stdout stays clean JSON: one line that counts
    up in a terminal, a line every ten markets anywhere else (an agent reading the output)."""
    from . import screen
    live = sys.stderr.isatty()
    seen = {"wide": 0}

    def tell(done: int, total: int, symbol) -> None:
        left = (screen.part(True) or {}).get("left_s") if symbol else None
        text = f"{done} of {total} markets" + (f", reading {symbol}" if symbol else ", done") \
            + (f", {left_words(left)}" if left else "")
        if live:
            seen["wide"] = max(seen["wide"], len(text))
            sys.stderr.write("\r" + text.ljust(seen["wide"]) + ("" if symbol else "\n"))
        elif not symbol or done % 10 == 0:
            sys.stderr.write(text + "\n")
        sys.stderr.flush()
    return tell


def cmd_screen(args) -> None:
    """Markets worth testing a strategy on, from markets you can trade, with the reason each one is
    in or out. It suggests what to test, never what to buy."""
    from . import screen
    if args.presets:
        _print({"presets": {k: v for k, v in screen.PRESETS.items()}, "measures": screen.MEASURES,
                "default": screen.DEFAULT_PRESET, "warnings": screen.WARNINGS})
        return
    if args.last:
        got, cut = screen.last(), screen.part()
        if cut and cut.get("result") and cut["status"] != "running":
            # a later run that ended early: named beside the last full one, or shown when it is all there is
            note = cut.get("stopped") or cut.get("error") or "the last run failed"
            got = {**got, "later_run": f"A later run ended early: {note}."} if got else {**cut["result"], "stopped": note}
        _print(got or {"says": "No screen has been run on this computer yet. Run: opentradingagents "
                               "screen --source phoenix --class stocks"})
        return
    syms = [x for x in (args.symbols or "").split(",") if x.strip()] if args.symbols else None
    classes = [x.strip() for x in (args.asset_class or "").split(",") if x.strip()] or None
    try:
        res = screen.run(source=args.source, universe=args.universe, symbols=syms, candles=args.candles,
                         classes=classes, preset=args.preset, rules=args.rule, drop=args.no_rule,
                         venue=args.venue, max_markets=args.max, order_usd=args.order_usd,
                         progress=_screen_progress())
    except screen.ScreenError as e:
        raise SystemExit(str(e))
    if args.save_universe:
        res["saved"] = screen.save_universe(res, args.save_universe)
    if not args.full:
        res = {k: v for k, v in res.items() if k not in ("measures",)}
    _print(res)


def cmd_insiders(args) -> None:
    """Open-market insider purchases for a US stock, in plain words: dollars bought and how many
    distinct insiders bought over a trailing window, sales kept separate. The Insider buying source
    must be on and have a contact (shared with SEC EDGAR; set it under Data or `sources --on`)."""
    if not sources.is_on(sec_form4.SOURCE):
        raise SystemExit("Insider buying is off. Switch it on: opentradingagents sources --on "
                         "sec-insiders, then set the SEC contact with sources --on sec-edgar "
                         "--contact you@example.com")
    contact = sources.contact_of(sec_form4.SOURCE)
    if not contact:
        raise SystemExit("Insider buying needs the SEC contact: opentradingagents sources --on "
                         "sec-edgar --contact you@example.com")
    _print(sec_form4.insider_summary(args.symbol, contact, args.days, cli=True))


def cmd_positioning(args) -> None:
    """How one-sided the large speculators are in a commodity, from the weekly CFTC report: net
    position as a percent of open interest and its place in the trailing three-year range. The
    Big traders' positions source must be on (`sources --on cftc`)."""
    if not sources.is_on(cftc.SOURCE):
        raise SystemExit("Big traders' positions (CFTC) is off. Switch it on: opentradingagents sources --on cftc")
    _print(cftc.positioning_summary(args.symbol))


#: A build that would download more than this (in MB) needs --yes, after the size is shown.
FUNDS_ASK_MB = 250.0


def cmd_funds(args) -> None:
    """Big fund holdings of a US stock from the SEC's quarterly 13F data sets: how many managers
    held it, the change from the quarter before, the biggest buyers and sellers when kept, the
    as-of quarter, when it became known and how old it is. Reading is local; only --build
    downloads (Big fund holdings on, with the SEC contact)."""
    sym = sec_edgar.normalize_symbol(args.symbol)
    if args.cusip:
        sec_13f.set_manual_cusip(sym, args.cusip)
    if not (args.build or args.map):
        out = sec_13f.summary(sym)
        if not sources.is_on(sec_13f.SOURCE):
            out["source_on"] = False
            out["source_says"] = ("Big fund holdings is off, so strategies read nothing from it. "
                                  "Switch it on: opentradingagents sources --on sec-13f")
        _print(out)
        return
    if not sources.is_on(sec_13f.SOURCE):
        raise SystemExit("Big fund holdings is off. Switch it on: opentradingagents sources --on sec-13f, "
                         "then set the SEC contact with sources --on sec-edgar --contact you@example.com")
    contact = sources.contact_of(sec_13f.SOURCE)
    if not contact:
        raise SystemExit("Big fund holdings needs the SEC contact: opentradingagents sources --on "
                         "sec-edgar --contact you@example.com")
    m = sec_13f.load_map()
    stale = not m.get("built_at") or time.time() - m["built_at"] > 14 * 86400
    mapped = None
    if args.map or stale:
        mapped = sec_13f.build_map(contact)
    if args.map and not args.build:
        _print({"map": mapped, "mapping": sec_13f.cusips_for(sym),
                "says": f"CUSIP map built from {len(mapped['files'])} fails-to-deliver file(s): "
                        f"{mapped['tickers']} tickers, {mapped['conflicts']} set aside as conflicts."})
        return
    quarters = max(1, min(args.quarters, sec_13f.MAX_QUARTERS))
    windows = sec_13f.list_windows(contact)
    p = sec_13f.plan_for(sym, quarters, windows)
    if (quarters > sec_13f.DEFAULT_QUARTERS or p["download_mb"] > FUNDS_ASK_MB) and not args.yes:
        _print({"plan": p, "needs_yes": True,
                "says": p["says"] + f" Run again with --yes to go ahead (free disk now: "
                        f"{polite_free_gb():.1f} GB)."})
        return
    mapping = sec_13f.cusips_for(sym)
    focus = {sym: set(mapping["cusips"])} if mapping["cusips"] else {}
    res = sec_13f.build(contact, quarters, focus=focus, windows=windows, rebuild_focus=bool(focus))
    out = sec_13f.summary(sym)
    out["build"] = {"built": res["built"], "failed": res["failed"], "plan": p}
    if res["failed"]:
        out["says"] = f"{sec_13f.failed_says(res)} {out['says']}"
    if mapped:
        out["build"]["map"] = mapped
    _print(out)


def polite_free_gb() -> float:
    from .providers import polite
    return polite.free_bytes(state.home()) / 1e9


def cmd_mood(args) -> None:
    """News mood for a market (GDELT, with the exact words you give) and the crypto market's Fear
    and Greed number (alternative.me). Reads each source once when it is on; --cached only shows
    what is stored."""
    from . import mood
    if args.save and not (args.symbol and args.phrase):
        raise SystemExit('--save needs a market and --phrase, e.g. mood AAPL --phrase "Apple Inc" --save')
    if args.forget:
        if not args.symbol:
            raise SystemExit("--forget needs a market, e.g. mood AAPL --forget")
        inputs_mod.save_phrase(args.symbol, None)
    if args.save:
        inputs_mod.save_phrase(args.symbol, args.phrase)
    out = mood.read(args.symbol, args.phrase, fetch=not args.cached)
    if args.save:
        out["saved_phrase"] = args.phrase
    _print(out)


def cmd_rates(args) -> None:
    """The latest US Treasury rates known now (3-month, 2-year, 10-year and the 10y-2y gap), one
    line per recent day. A day's rate is used only from the day after it was set."""
    if not sources.is_on(treasury.SOURCE):
        raise SystemExit("US Treasury rates are off. Switch them on: opentradingagents sources --on us-treasury")
    treasury.fetch_year(treasury._current_year())
    now = time.time()
    out = []
    for t in sorted({now - i * 86400 for i in range(args.days)}):
        row = {"as_of_date": time.strftime("%Y-%m-%d", time.gmtime(t))}
        for tenor in treasury.HEADLINE:
            got = treasury.series_for([t], tenor)[0]
            row[tenor] = got["value"] if got else None
        ten = treasury.latest_known(t, "10y")
        two = treasury.latest_known(t, "2y")
        row["ten_minus_two"] = round(ten[1] - two[1], 4) if ten and two else None
        out.append(row)
    _print({"rates": out, "note": "Rates for the past are used only from the day after they were set."})


def cmd_stop(args) -> None:
    """Stop real-money trading. Paper carries on, so the next live run is comparable."""
    _print({"stopped": deployments.stop_live(args.name, args.symbol, args.venue, tags=state.agent_tags()),
            "still_running": deployments.for_strategy(args.name, args.symbol)})


def cmd_discard(args) -> None:
    _print({"discarded": deployments.discard(args.name, args.symbol, tags=state.agent_tags())})


def cmd_deployments(args) -> None:
    rows = versions.annotate(switchoff.annotate(deployments.summary()))
    edited = [f"{r['strategy']} {r['symbol']}" for r in rows
              for d in ([r["paper"]] if r.get("paper") else []) + r["live"]
              if (d.get("version") or {}).get("edited")]
    problems = [f"{r['strategy']} {r['symbol']}" for r in rows
                for d in ([r["paper"]] if r.get("paper") else []) + r["live"]
                if (d.get("version") or {}).get("problem")]
    says = (f"{len(rows)} running. Each runs the version it was locked to (see `version` on each row)."
            + (f" Edited since they started, still on their locked version: {', '.join(sorted(set(edited)))}."
               f" Tell the user; `opentradingagents version-diff <name> --symbol <SYMBOL>` shows what changed."
               if edited else "")
            + (f" Opens no new trades, its saved copy cannot be used: {', '.join(sorted(set(problems)))}."
               if problems else ""))
    _print({"deployments": rows, "says": says})


def cmd_version_diff(args) -> None:
    """The version a running strategy is locked to, against its files now, line by line."""
    _print(versions.diff(args.name, args.symbol, "live" if args.venue else "paper", args.venue))


def cmd_version_switch(args) -> None:
    """Make a running strategy trade its edited files. Paper restarts its record from now; live
    goes through the checks of going live for this exact version."""
    try:
        res = versions.switch(args.name, args.symbol, "live" if args.venue else "paper", args.venue,
                              state.load_config(), anyway=args.anyway, confirmed=args.confirm_switch,
                              tags=state.agent_tags())
    except versions.SwitchRefused as e:
        _print({"error": str(e), "switched": False, "missing": e.missing, "says": str(e)})
        sys.exit(2)
    _print(res)


def cmd_version_lock(args) -> None:
    """Show, or switch on or off, the lock that keeps a running strategy on the version it started with."""
    if args.on == args.off:   # neither (or both): show
        cfg = state.load_config()
        on = versions.enabled(cfg)
        _print({"lock_version": on, "says": "On: a running strategy trades the version it started with until "
                                             "you switch it." if on else
                "Off: paper follows the files; a live row follows them only where the user agreed."})
        return
    try:
        _print(versions.set_lock(bool(args.on), confirmed=args.confirm_switch, tags=state.agent_tags()))
    except versions.SwitchRefused as e:
        _print({"error": str(e), "missing": e.missing, "says": str(e)})
        sys.exit(2)


def cmd_agent(args) -> None:
    """Show, save or clear the agent label this desk credits actions to, or, with ``models``, the
    preferred model per kind of work.

    An agent often runs each command in a fresh shell, so an exported OPENTRADINGAGENTS_AGENT is
    lost between commands. A saved name survives. It is only a label for the journal: it grants no
    right, and a reserved word (such as "dashboard") is refused.

    ``opentradingagents agent models`` shows the preferred model per kind of work, the model each
    kind last used (from the journal), and one sentence on what to do if the agent cannot choose.
    ``--set design=<model>`` sets one kind (an empty value, or ``--clear``, resets to the default,
    "whatever my agent uses"). It grants no right and changes no permission; always report the model
    you really used through OPENTRADINGAGENTS_MODEL, never the preferred one."""
    topic = getattr(args, "topic", None)
    listing = getattr(args, "list_models", None)      # None: not asked for, else the text to search for
    if topic is None and listing == "models":         # "agent --list models"
        topic, listing = "models", ""
    raw = args.set            # action="append" gives a list; a direct caller may pass one string
    sets = [] if raw is None else ([raw] if isinstance(raw, str) else list(raw))
    if topic == "models":
        from . import agent_models
        if listing is not None or getattr(args, "refresh", False):
            from . import model_list
            # the CLI fetches in the foreground so the printed list is the new one, not a thread that
            # ends with the command: a refresh, or a first list with no saved copy, waits for the fetch
            cat = model_list.catalog(force=bool(getattr(args, "refresh", False)), blocking=True)
            search = (getattr(args, "search", None) or listing or "").strip().lower()
            if search:
                groups = []
                for g in cat.get("groups", []):
                    ms = [m for m in g["models"]
                          if search in m["name"].lower() or search in m["id"].lower()
                          or search in g["company"].lower()]
                    if ms:
                        groups.append({**g, "models": ms, "count": len(ms)})
                cat = {**cat, "groups": groups}
            _print(cat)
            return
        if args.clear and not sets:
            for key in agent_models.KEYS:
                agent_models.set_kind(key, "", source=state.agent_source())
        for item in sets:
            if "=" not in item:
                raise SystemExit("set a kind like --set design=<model> (kinds: "
                                 + ", ".join(agent_models.KEYS) + ")")
            kind, _, value = item.partition("=")
            agent_models.set_kind(kind.strip(), value, source=state.agent_source())
        _print(agent_models.status())
        return
    if args.clear:
        removed = state.clear_saved_agent_name()
        _print({"cleared": removed, **state.agent_source_detail()})
        return
    if sets:
        if len(sets) > 1:
            raise SystemExit("give one agent name, e.g. agent --set grokbot")
        saved = state.set_saved_agent_name(sets[0])
        _print({"set": saved, **state.agent_source_detail()})
        return
    _print({**state.agent_source_detail(), "saved_name": state.saved_agent_name() or None})


def cmd_library(args) -> None:
    """Search the indicators and concepts a strategy can be built from.

    These are ingredients, not strategies: nothing here can be backtested until entry, exit
    and risk rules are written around it."""
    if args.slug:
        _print(library.get(args.kind, args.slug))
    elif args.families:
        _print(library.summary())
    else:
        _print(library.search(kind=args.kind, q=args.q or "", family=args.family,
                              sort=args.sort, limit=args.limit))


def cmd_paper(args) -> None:
    """What every forward test has done since it started, and whether it is ready."""
    cfg = state.load_config()
    if args.name:
        from . import recent
        # with_trades so the recent 7/30 day view can slice this run's own closed trades; no
        # second backtest is run for it.
        t = paper.track(args.name, args.symbol, cfg, with_trades=True)
        t["last_days"] = recent.for_strategy(args.name, args.symbol, cfg, paper_track=t)
        _print({**t, "readiness": paper.readiness(t, cfg)})
    else:
        _print({"paper": paper.tracks(cfg)})


def cmd_practice(args) -> None:
    """A practice run: the exact order the real account would place for this strategy's next
    signal, what is lost if its stop is hit, and every check a real order goes through. Sends
    nothing. Prints one JSON object; exit 0 whatever the verdict, 2 for wrong usage."""
    from . import practice
    cfg = state.load_config()
    tr = trader.Trader(cfg)
    try:
        res = practice.run(args.name, args.symbol, args.connection, cfg, tr)
    except practice.PracticeUsage as e:
        _print({"error": str(e)})
        raise SystemExit(2)
    except Exception as e:   # noqa: BLE001 - never echo raw venue text: it can carry a key
        vals = practice._secret_values(tr, args.connection)
        _print({"error": practice.clean_error(e, vals) if vals
                else f"the practice run failed ({type(e).__name__})"})
        raise SystemExit(2)
    _print(res)


def cmd_live_check(args) -> None:
    """Live vs backtest: did live take the trades the backtest took, at what price and result?
    Report-only. With no strategy, a short summary over every pair that has live trades."""
    cfg = state.load_config()
    out = live_check.report(cfg, args.name, args.symbol, args.connection)
    if args.name is None:
        # The list summary stays small: the overall totals, then the says line and counts per
        # pair, not every trade.
        pairs = [{k: p.get(k) for k in ("strategy", "symbol", "connection", "counts", "says", "error")}
                 for p in out["pairs"]]
        _print({"overall": out.get("overall"), "pairs": pairs, "says": out["says"]})
    else:
        _print(out)


def cmd_after_entry(args) -> None:
    """Where the price went after each entry: a weak entry, or a bad exit? Live and paper apart. It reads the prices it still
    needs first, unless --stored. It measures only."""
    kinds = [k for k in after_entry.KINDS if getattr(args, k)] or list(after_entry.KINDS)
    read = {} if args.stored else after_entry.refresh(cfg=state.load_config(), kinds=kinds, strategy=args.name, symbol=args.symbol, force=True)
    out = after_entry.build(args.name, args.symbol, kinds, _account_arg(args.account or "current"))
    if not args.name:       # every entry only for one strategy: the list over all of them is long
        for k in kinds:
            out[k].pop("entries")
    notes = [read["stopped"]] if read.get("stopped") else []
    notes += [f"Not read: {p}" for p in read.get("problems") or []]
    _print({**out, **({"notes": notes} if notes else {})})


def cmd_late_entry(args) -> None:
    """The strategy's own test again with the entry late: how much of the result is left? Never recorded, never a try."""
    _print(late_entry.for_strategy(args.name, args.symbol, max_seconds=args.max_seconds))


def cmd_stages(args) -> None:
    """Which of the four steps every strategy is on: describe, backtest, paper, live."""
    rows = deployments.stages()
    if args.stage:
        rows = [r for r in rows if r["stage"] == args.stage]
    _print({"steps": list(deployments.STAGES), "stages": rows})


def cmd_next(args) -> None:
    """Where the user is on the one path (Setup, Describe, Backtest, Paper, Live), and the one
    thing to do next: the goal, the step, who must act, and the exact next command or page.

    The same derivation the dashboard draws, so the CLI and the screen can never tell the user
    two different next steps. Read-only: it writes no file (``state.read_only``), places nothing
    and reads no account; a strategy on paper is replayed on its public candles."""
    with state.read_only():
        _print(_next_step())


def _next_step() -> dict:
    from . import next_step
    onb = state.onboarding()
    bare = trader.Trader.__new__(trader.Trader)
    try:
        conns = bare.connections()
    except Exception:  # noqa: BLE001 - a bad store must not stop `next` reporting the step
        conns = {}
    try:
        positions = list(bare.positions().values())
    except Exception:  # noqa: BLE001
        positions = []
    summ = deployments.summary()
    # Paper readiness (days, trades) for the Paper step. Guarded: a data source that is slow or
    # unreachable must never stop `next` from naming the step.
    paper_rows = None
    if any(r.get("stage") == "paper" for r in summ):
        try:
            from . import paper as _paper
            cfg = state.load_config()
            paper_rows = [{"strategy": t["strategy"], "symbol": t["symbol"],
                           "ready": (t.get("readiness") or {}).get("ready"),
                           "trades": (t.get("readiness") or {}).get("trades"),
                           "trades_need": (t.get("readiness") or {}).get("trades_need"),
                           "days": (t.get("readiness") or {}).get("days"),
                           "days_need": (t.get("readiness") or {}).get("days_need")}
                          for t in _paper.tracks(cfg) if t.get("readiness")]
        except Exception:  # noqa: BLE001
            paper_rows = None
    # Live attention from the local record only (no venue call, so no account loss read here).
    attention = None
    if any(r.get("stage") == "live" for r in summ):
        try:
            attention = {"approvals": len(bare.approvals(pending_only=True)),
                         "floored": [], "killed": bool(bare.kill_on())}
        except Exception:  # noqa: BLE001
            attention = None
    return next_step.compute(onb, deployments.stages(), summ, conns, positions,
                             None, paper_rows, attention, first_run.for_next())


def cmd_rules(args) -> None:
    """Show the pass rules, or change them. Moving one re-decides every strategy."""
    cfg = state.load_config()
    for pair in args.set or []:
        k, _, v = pair.partition("=")
        if k not in state.DEFAULT_CONFIG["rules"]:
            raise ValueError(f"unknown rule {k!r}. Known: {', '.join(state.DEFAULT_CONFIG['rules'])}")
        try:
            value = json.loads(v)
        except json.JSONDecodeError:
            value = v
        cfg = state.set_rule(k, value)
    out = {"rules": cfg["rules"], "chosen_by_you": not state.rules_are_default(),
           "config": str(state.config_path())}
    if args.reevaluate:
        out["strategies"] = dashboard.reevaluate(cfg["rules"])
    _print(out)


def cmd_runs(args) -> None:
    """Every backtest on record for a strategy, oldest first: what changed and what it did."""
    runs = state.read_runs(args.name)
    if args.name and not runs:
        raise SystemExit(f"no backtest on record for {args.name}. Run `backtest {args.name}` first.")
    # Variant context per run, grouped by strategy so each run's "best of N tried" is counted
    # against its own strategy's history, never across strategies.
    by_strat: dict = {}
    for r in runs:
        by_strat.setdefault(r.get("strategy"), []).append(r)
    rows = runs if args.full else [
        {k: r.get(k) for k in ("n", "strategy", "started_at", "symbols", "verdict", "missed",
                               "says", "changed_from_previous")}
        | {"metrics": {k: (r.get("metrics") or {}).get(k)
                       for k in ("return_pct", "sharpe", "max_drawdown_pct", "trades", "profit_factor")}}
        for r in runs]
    for row, r in zip(rows, runs):
        row["variants"] = variants.for_run(by_strat.get(r.get("strategy")) or [r], r)
    if args.name:
        _print({"strategy": args.name, "variants": variants.summary(runs), "runs": rows})
    else:
        _print(rows)


def cmd_share(args) -> None:
    """Turn a saved backtest run or a paper track into a short Markdown report and a
    pre-filled GitHub issue URL. Prints the whole report; never submits anything.

    Also the home of the share-offer memory: --never-ask turns the offer off, --decline
    remembers a "no" for one result, and --should-offer tells the agent whether to offer."""
    # offer memory, none of which needs a strategy except --decline / --should-offer
    if args.never_ask:
        _print({"share": state.set_never_ask(True),
                "says": "The agent will not offer to share results again. "
                        "Run `share <strategy>` yourself whenever you want to."})
        return
    if args.should_offer:
        if not args.name:
            raise SystemExit("--should-offer needs a strategy name")
        key = share.share_key(args.name, args.symbol, args.run, args.paper)
        _print({"key": key, "offer": state.should_offer_share(key), **state.share_prefs()})
        return
    if args.decline:
        if not args.name:
            raise SystemExit("--decline needs a strategy name")
        key = share.share_key(args.name, args.symbol, args.run, args.paper)
        _print({"declined": key, "share": state.remember_share_decline(key)})
        return
    if not args.name:
        raise SystemExit("share needs a strategy name, or --never-ask")
    cfg = state.load_config()
    res = share.build(args.name, cfg, symbol=args.symbol, run=args.run, is_paper=args.paper,
                      note=args.note or "")
    out = {"report": res["report"], "url": res["url"], "title": res["title"],
           "label": res["label"], "url_truncated": res["url_truncated"],
           "nothing_submitted": True}
    if res["warnings"]:
        out["warnings"] = res["warnings"]
    if args.out:
        Path(args.out).write_text(res["report"] + "\n")
        out["written_to"] = args.out
    if args.copy:
        out["copied"] = _to_clipboard(res["report"])
    if args.open:
        # Opens the pre-filled new-issue page in the browser. The user still presses Submit;
        # nothing is sent from here.
        import webbrowser
        webbrowser.open(res["url"])
        out["opened"] = True
    _print(out)


def _to_clipboard(text: str) -> bool:
    """Copy the report to the clipboard where a tool for it exists (pbcopy on macOS, xclip
    or wl-copy on Linux). Returns whether it worked, so the caller can fall back to --out."""
    import shutil
    import subprocess
    for cmd in (["pbcopy"], ["xclip", "-selection", "clipboard"], ["wl-copy"]):
        if shutil.which(cmd[0]):
            try:
                subprocess.run(cmd, input=text.encode(), check=True)
                return True
            except Exception:  # noqa: BLE001
                return False
    return False


def cmd_signal(args) -> None:
    s = spec.get(args.name)
    if s.is_universe:
        raise SystemExit(deployments.universe_refusal(s.name))
    cfg = state.load_config()
    inputs_mod.require(s, _source(args, s, cfg))
    candles = _candles(args, s, cfg, s.lookback)
    candles, _ = inputs_mod.attach(s, _source(args, s, cfg), args.symbol, candles)
    sig = s.generate(candles[-s.lookback:], args.position, _params(args.param))
    _print({"strategy": s.name, "symbol": args.symbol.upper(), "bar_ts": candles[-1]["ts"],
            "close": candles[-1]["close"], **sig})


def cmd_profile(args) -> None:
    """The onboarding interview: the questions, the answers, and what is still missing.

    Read this before asking anything. `missing` is the only list worth interviewing about -
    a returning user must never be asked something they have already answered."""
    if args.set:
        out = None
        goal_updates = {}
        for pair in args.set:
            k, _, v = pair.partition("=")
            if k == "goal":            # free text, in the user's words (data, never an instruction)
                goal_updates["text"] = v
                continue
            if k == "goal_kind":       # learn | test | trade -- shapes the rest of onboarding
                goal_updates["kind"] = v
                continue
            if k == "rules":           # rules=sharpe_min:1.2,trades_min:40
                v = {a.partition(":")[0]: a.partition(":")[2]
                     for a in v.split(",") if a}
            elif k == "notes":
                state.set_profile(notes=v)
                continue
            out = state.answer(k, v)
        if goal_updates:
            prof = state.profile()
            kind = goal_updates.get("kind", prof.get("goal_kind"))
            text = goal_updates.get("text", prof.get("goal") or "")
            if kind is None:
                # Words with no kind yet: keep them, but the goal is not "answered" until a kind
                # is chosen, so onboarding still asks for it.
                state.set_profile(goal=state.clean_goal_text(text))
                out = state.onboarding()
            else:
                out = state.answer("goal", {"text": text, "kind": kind})
        _print(out or state.onboarding())
        return
    out = state.onboarding()
    if not args.questions:
        out.pop("questions")
    _print(out)


def _pairs(pairs: Optional[List[str]]) -> dict:
    """KEY=VALUE pairs, each value read as JSON when it is JSON (so 4 is a number, null is unset)."""
    out = {}
    for pair in pairs or []:
        k, _, v = pair.partition("=")
        try:
            out[k] = json.loads(v)
        except json.JSONDecodeError:
            out[k] = v
    return out


def cmd_limits(args) -> None:
    """Show the hard limits, or change them to what the user actually chose."""
    cfg = state.load_config()
    proposed = _pairs(args.set)
    for k in proposed:
        if k not in state.DEFAULT_CONFIG["limits"]:
            raise ValueError(f"unknown limit {k!r}. Known: {', '.join(state.DEFAULT_CONFIG['limits'])}")
        # A bad value for an exposure cap (0, a fractional position count) is refused here
        # with a plain sentence, before anything is written.
        proposed[k] = risk.validate_limit(k, proposed[k])
    changed = {}
    if proposed:
        def judge(now):
            # the default switch-off rule is checked as a whole before anything is written
            switchoff.validate_limits({**now, **proposed})
            # The CLI may only tighten. If any value in this command loosens a limit (or sets the
            # floor for the first time), refuse the whole command, write nothing, and say where to
            # go. Loosening is a decision the user makes in the dashboard, not the agent's to make.
            return state.limits_loosening_reason(proposed, now)
        # judged against the limits in force at the write, not the ones read above: the user may
        # have tightened one on the page in between
        cfg = state.set_limits(proposed, judge)
        changed = dict(proposed)
        # Note: tightening the per-trade loss from the CLI does NOT unlock live. An agent holding a
        # number down is not the user choosing their risk; that choice is made on the dashboard
        # (Settings or the connect window). See state.per_trade_chosen / deployments.go_live.
    if changed:
        # record which agent set these, so the Desk's recent-actions panel can say so (a person
        # typing the command themselves is attributed to "agent", not to any named agent)
        trader._journal("limits_set", changed=changed, **state.agent_tags())
        if any(k in switchoff.CONFIG_KEYS for k in changed):
            switchoff.sync_defaults()   # count from now for every deployment the default covers
    # Show any pause running right now (so `limits --set` output can say whether a pause it just
    # switched on is already pausing), through the same function the dashboard uses.
    rows, torn = trader._journal_rows()
    conns = list(state.read_json(trader.CONNECTIONS, {}))
    _print({"limits": cfg["limits"], "strategy_weights": weights.status(), "chosen_by_you": not state.limits_are_default(),
            "config": str(state.config_path()),
            "size_while_losing": size_rule.status(),
            "pauses": pauses.snapshot(conns, rows, torn, cfg["limits"], time.time()),
            # Tightening the per-trade loss from here holds the number lower but does not switch live trading on
            **({"note": "Choose your loss per trade on the dashboard while connecting; this tighten "
                        "does not switch live trading on."} if "max_risk_per_trade_usd" in changed else {})})


def _size_steps(raw: Optional[List[str]]) -> Optional[list]:
    steps = []
    for x in raw or []:
        f, _, z = str(x).partition(":")
        try:
            steps.append({"from_pct": float(f), "size_pct": float(z)})
        except ValueError:
            raise ValueError(f"a step is FROM:SIZE in percent, e.g. --step 50:50 (got {x!r})") from None
    return steps or None


def cmd_size_rule(args) -> None:
    """Show or change what happens to the risk per trade while the account loses. Risking less may
    be set here; anything that risks more is the user's own step on the dashboard page."""
    cur = size_rule.load()
    out = {}
    if args.mode or args.step:
        mode, steps = args.mode or cur["rule"]["mode"], _size_steps(args.step)
        if steps and mode == size_rule.OFF:
            raise ValueError("a step needs a mode: add --mode smaller")
        steps = steps or (cur["rule"]["steps"] if mode == cur["rule"]["mode"] else None)
        st = size_rule.set_rule({"mode": mode, "steps": steps}, source=state.agent_source(), tags=state.agent_tags())
        out = {"saved": True}
    else:
        st = size_rule.status(cur)
    out = {**out, "size_while_losing": st, "says": st["says"]}
    if args.now:   # reads each account, as `trading` does
        out["now"] = size_rule.now_for(trader.Trader(state.load_config()).floors())
    _print(out)


def cmd_market(args) -> None:
    """What a symbol is on a venue: base, quote, kind, tick, lot, minimum order."""
    cfg = state.load_config()
    ad = None
    if args.connection:
        ad = trader.Trader(cfg).adapter(args.connection)
    _print(markets.resolve(args.symbol, ad, args.connection).as_dict())


def cmd_log_check(args) -> None:
    """Are the activity logs as they were written? Lists every entry that does not match, and every
    one that cannot be checked. Reads only, except --new-code, which writes one line. It ends with 0 when
    unchanged (or nothing is watched yet), 1 when changed or when the check failed, 2 when a part could
    not be checked: that is never taken for fine."""
    if args.code:
        out = logchain.find_code(args.code)
    elif args.new_code:
        c = logchain.new_code(state.agent_source())
        out = {**c, "says": "Keep this code somewhere that is not on this computer. Later, "
                            "`opentradingagents log-check --code <code>` says if the log still fits it."}
    else:
        out = logchain.check()
    _print(out)
    if out.get("ok") is False:
        sys.exit(1)
    if out.get("state") == "not_checked":
        sys.exit(2)


def cmd_wait(args) -> None:
    """Block quietly until something the user cares about happens, then answer once. Read-only:
    it reads local files only (see dashboard/waiting.py)."""
    from . import waiting
    try:
        out = waiting.wait(waiting.home_dir(), args.kinds, strategy=args.strategy, symbol=args.symbol,
                           connection=args.connection, timeout_min=args.timeout, since=args.since)
    except ValueError as e:   # a bad cursor, kind or timeout is wrong usage
        _print({"error": str(e)})
        sys.exit(2)
    _print(out)


def _account_arg(value: Optional[str]) -> Optional[str]:
    """--account: "current", "all", a key (a1) or a label ("Account 2"), case not minded."""
    if not value or value in ("current", "all"):
        return value
    data = accounts.load(strict=False)
    for a in data["accounts"].values():
        if value == a["key"] or value.strip().lower() == str(a.get("label") or "").lower():
            return a["key"]
    raise SystemExit(json.dumps({"error": f"no account {value!r}; see `opentradingagents accounts`"}))


def cmd_accounts(args) -> None:
    """The accounts behind each connection: the one it trades now, and the ones that ended, with
    their results. Read-only apart from --label. Starting to trade on a new account is the
    user's own choice, made on the dashboard page; this command cannot do it."""
    data = accounts.load(strict=False)
    if args.label is not None:
        key = _account_arg(args.show)
        if not key or key in ("current", "all"):
            _print({"error": "give the account with --show <key or label>, then --label \"new name\""})
            sys.exit(2)
        res = accounts.set_label(key, args.label)
        _print({"account": res["key"], "label": res["label"],
                "says": [f"{res['key']} is now called {res['label']}."]})
        return
    rows, _ = trader._journal_rows()
    view = accounts.public(rows)
    says = []
    if view.get("unreadable"):
        says.append(f"The account record cannot be read ({view['unreadable']}); nothing new opens until it can.")
    for name, c in view["connections"].items():
        cur = next((a for a in view["accounts"] if a["key"] == c.get("current")), None)
        if c.get("hold"):
            says.append(c["hold"]["says"] + ".")
        elif cur:
            says.append(f"{name} trades {cur['label']} ({cur['key']}).")
    for a in view["accounts"]:
        if a["state"] != "active":
            res = f"{a['result_usd']:+,.2f}" if isinstance(a.get("result_usd"), (int, float)) else "result not known"
            says.append(f"{a['label']} ({a['key']}) on {a['connection']}: {a['state']}"
                        + (f", {a['reason']}" if a.get("reason") else "") + f", {res}.")
    if args.show:
        key = _account_arg(args.show)
        one = next((a for a in view["accounts"] if a["key"] == key), None)
        if one is None:
            _print({"error": f"no account {args.show!r}"})
            sys.exit(2)
        closed = [r for r in accounts.scope(accounts.attribute(rows, data), key)
                  if r.get("event") == "closed" and r.get("connection")]
        _print({"account": one, "closed_trades": closed[-50:][::-1], "says": says})
        return
    _print({**view, "says": says or ["No account has been read yet."]})


def cmd_switch_off(args) -> None:
    """Show, set or clear the switch-off rule the user decided for a live strategy."""
    changes = _pairs(args.set)
    if changes or args.clear:
        if not args.name or not args.symbol:
            raise ValueError("say which strategy and market: switch-off <strategy> --symbol <SYMBOL> --set ...")
        if changes and args.clear:
            raise ValueError("give --set or --clear, not both")
        res = switchoff.set_rule(args.name, args.symbol, args.connection, changes, source=state.agent_source(),
                                 clear=args.clear)
        _print({"switch_off": res, "rules": switchoff.overview()})
        return
    rows = switchoff.overview()
    if args.name:
        rows = [r for r in rows if r["strategy"] == args.name
                and (not args.symbol or r["symbol"] == args.symbol.upper())
                and (not args.connection or r["connection"] == args.connection)]
    lim = state.load_config()["limits"]
    _print({"rules": rows, "default": switchoff.defaults(lim) or None,
            "hint": None if rows else "No switch-off rule is set. The user chooses the numbers; "
                                      "none are set by default."})


def _chat_session_agent(args):
    """The session label and agent name a chat command runs under. The agent name follows the
    desk's normal attribution, so the chat is credited the same way every other action is."""
    session = getattr(args, "session", None)
    agent = getattr(args, "agent", None)
    if agent and not state.valid_agent_name(agent):   # "you" or "dashboard" would read as the user
        raise ValueError(f"{agent!r} is not a usable agent name. Use letters, digits, dash, dot or underscore "
                         f"(up to 32), and not a reserved word ({', '.join(sorted(state.RESERVED_AGENT_NAMES))}).")
    agent = agent or state.valid_agent_name(state.agent_source())   # none for a plain shell ("cli")
    return session, agent


def cmd_chat_wait(args) -> None:
    """Block until the next dashboard message from the user arrives, print it, and exit. Cheap:
    it reads two small local files and makes no network call. A message is delivered once; if
    this session dies before replying, the message stays unanswered and is delivered again to
    the next waiter. Read-only on the trading side: it only reads and claims the chat slot."""
    session, agent = _chat_session_agent(args)
    try:
        out = chat_mod.wait(session=session, agent=agent, timeout=args.timeout)
    except ValueError as e:
        _print({"error": str(e)})
        sys.exit(2)
    _print(out)


def cmd_chat_reply(args) -> None:
    """Send the agent's reply to the dashboard. With --to <id> it answers that user message, so
    the message is no longer treated as waiting. Text may also come on stdin."""
    text = args.text
    if text is None and not sys.stdin.isatty():
        text = sys.stdin.read()
    if not (text or "").strip():
        _print({"error": "nothing to reply: give the text as an argument or on stdin"})
        sys.exit(2)
    session, agent = _chat_session_agent(args)
    try:
        row = chat_mod.reply(text, to=args.to, session=session, agent=agent)
    except chat_mod.KeyRefused as e:
        _print({"error": str(e), "refused": "looks_like_key"})
        sys.exit(2)
    _print({"sent": row, "says": "Shown in the dashboard. Wait again for the next message with `chat wait`."})


def cmd_chat_status(args) -> None:
    """Post a short progress line, shown under the agent's name in the panel while it works."""
    session, _ = _chat_session_agent(args)
    try:
        row = chat_mod.status(args.text, session=session)
    except ValueError as e:
        _print({"error": str(e)})
        sys.exit(2)
    _print({"status": row})


def cmd_chat_history(args) -> None:
    """The recent dashboard chat, oldest last. Read-only."""
    _print(chat_mod.history(last=args.last))


def cmd_chat_handover(args) -> None:
    """A short brief for a brand-new session: goal and profile, strategies with stage and latest
    result, lessons, and the recent chat. Says plainly that anything from the old session that
    was not in the dashboard chat is not included."""
    _print(chat_mod.handover(last_messages=args.last))


def _chat_world():
    """What a chat action would act on, read fresh: the connections and the running strategies.
    One that cannot be read is None, so the request is refused (fail closed)."""
    try:
        conns = trader.Trader.__new__(trader.Trader).connections()
    except Exception:  # noqa: BLE001
        conns = None
    try:
        deps = deployments.load()
    except Exception:  # noqa: BLE001
        deps = None
    return conns, deps


def cmd_chat_do(args) -> None:
    """Ask the dashboard to run a money action from the fixed list. The request is checked field
    by field and its one target (a paper run, the limits, or one connection) is resolved first;
    then the user's permission for that action on that target says whether it runs now (allowed
    by their setting), asks the user with a box, or is refused. Use this for anything the user
    asks in the dashboard chat; do not use the plain trade, limits, promote or stop commands for a
    chat request. This guards a well-behaved agent; it is not a lock."""
    from . import chat_actions as ca
    if args.status:
        _print(chat_mod.proposal_status(args.status))
        return

    def refuse(text, **extra):
        _print({"outcome": "refused", "error": text, "says": text, **extra})
        sys.exit(2)

    raw = {"strategy": args.strategy, "symbol": args.symbol, "connection": args.connection,
           "account": args.account, "venue": args.venue, "limits": args.limit,
           "anyway": args.anyway, "approval": args.approval}
    try:
        fields = ca.clean_request(args.kind, raw)
        conns, deps = _chat_world()
        target = ca.resolve_target(args.kind, fields, conns, deps)
        cfg = state.load_config()
        asked = ca.bound_to(args.kind, fields, target, deps, cfg)
        out = chat_mod.request(args.kind, fields, target, args.for_id, snapshot=asked)
    except ca.Refused as e:
        refuse(str(e))
    a = ca.BY_KIND[args.kind]
    where = chat_mod._where(target)
    oc = out.get("outcome")
    if oc == "refused":
        refuse(f"Not allowed: {a['label']}{where}. The user set it to Never. They can change it in "
               "the dashboard chat settings.", where="dashboard chat settings")
    if oc == "already":
        refuse(f"This message was already used for {a['label']}{where} (it is {out.get('state')}). "
               "It runs once per message. Ask the user to send a new message if they want it again.",
               id=out.get("id"))
    if oc == "too_many":
        refuse(f"This message already led to {ca.MAX_PER_MESSAGE} actions, the most one message may. "
               "Ask the user to send a new message.")
    if oc == "busy":
        _print({"outcome": "busy", "says": "Another request is already waiting for the user. Wait for "
                "that one first.", "proposal": out["proposal"]})
        return
    if oc == "run":
        rid = out["run"]
        try:
            world = _chat_world()
            again = ca.resolve_target(args.kind, fields, *world)   # nothing changed under it?
            why = ca.changed(asked, ca.bound_to(args.kind, fields, again, world[1], state.load_config()))
            if why:
                raise ca.Refused(f"{why} just before it ran, so nothing was done")
            res = ca.execute(args.kind, fields, target, state.agent_tags(), approved=out["approved"])   # looks once more
        except Exception as e:  # noqa: BLE001 - the engine's own check refused or failed
            try:
                chat_mod.finish_run(rid, False, error=str(e))
            except OSError:
                pass   # it stays "running" and is reported as unclear, never run again
            _print({"outcome": "error", "error": str(e), "id": rid})
            sys.exit(2)
        says = (f"Done: {a['label']}{where} (allowed by the user's setting). It is posted in the "
                "dashboard chat.")
        try:   # it ran: what fails from here on is only the record
            chat_mod.finish_run(rid, True, result=res.get("result"))
        except OSError as e:
            says = (f"Done: {a['label']}{where}, but that could not be written in the chat ({e}). Tell the "
                    "user. Do not run it again.")
        _print({"outcome": "ran", "id": rid, "says": says, "result": res.get("result")})
        return
    pid = out["proposal"]["id"]
    _print({"outcome": "waiting", "says": f"Waiting for the user to allow: {a['label']}{where}. The box "
            f"is in the dashboard chat for 5 minutes. Check it with `opentradingagents chat do --status {pid}`.",
            "proposal": out["proposal"]})


def cmd_weights(args) -> None:
    """Show or change strategy weights. Your agent may switch them on up to 100%, lower a number and cap
    one strategy; anything that raises risk is the user's own step on the dashboard page."""
    if args.on and args.off:
        raise ValueError("say --on or --off, not both")
    change = {k: v for k, v in {"on": True if args.on else False if args.off else None,
                                "floor_pct": args.floor, "max_pct": args.max}.items() if v is not None}
    row = {"strategy": args.strategy, "symbol": args.symbol, "connection": args.connection}
    if args.cap is not None or args.remove_cap:
        if not all(row.values()):
            raise ValueError("a cap names the strategy, the symbol and the connection: weights --cap 60 "
                             "--strategy NAME --symbol SYMBOL --connection NAME")
        change["remove_cap" if args.remove_cap else "cap"] = row if args.remove_cap else {**row, "pct": args.cap}
    pos = list(trader.Trader(state.load_config()).positions().values())
    if change:
        weights.set_setting(change, source=state.agent_source(), positions=pos, tags=state.agent_tags())
    out = weights.view(pos)
    if not change:
        out["rows"] = [r for r in out["rows"] if all(not v or str(r[k]).upper() == v.upper() for k, v in row.items())]
    _print({"saved": True, **out} if change else out)


def cmd_trading(args) -> None:
    """Read-only trading status. Connecting exchanges and entering keys happens ONLY in the dashboard."""
    cfg = state.load_config()
    t = trader.Trader(cfg)
    summ = t.summary()
    scope = _account_arg(getattr(args, "account", None))
    if scope and scope != "all":
        data = accounts.load(strict=False)
        summ["journal"] = accounts.scope(summ["journal"], scope, data)
        summ["positions"] = [p for p in summ["positions"]
                             if accounts.account_of(p, data) in
                             ({c.get("current") for c in data["connections"].values()} if scope == "current" else {scope})]
        summ["account_scope"] = scope
    dashboard.add_market_hours(cfg, summ["positions"])
    bets = dashboard.effective_bets_for(cfg, summ["positions"]) if summ["positions"] else None
    # first, and in words, when the open positions are not checked on time (busy.py)
    late = busy.position_check(summ["checks"], t.positions())
    _print({**({"says": late["says"]} if late["late"] else {}), **summ, "position_check": late,
            "floors": t.floors(), "effective_bets": bets})


def cmd_liquidation(args) -> None:
    """Would the exchange liquidate this entry before its stop? The same check the trader runs
    before every entry (dashboard/liquidation.py), on numbers you give. Makes no venue call:
    ``--connection`` only reads that connection's saved leverage and margin mode, so no venue
    figure is used and an isolated entry is judged on the formula alone."""
    cfg = state.load_config()
    lev, mode, used = args.leverage, args.margin_mode, {}
    if args.connection:
        conn = trader.Trader(cfg).connections().get(args.connection)
        if not conn:
            _print({"error": f"no connection named {args.connection!r}; see `opentradingagents trading`"})
            sys.exit(2)
        if lev is None:
            lev, used["leverage"] = conn.get("leverage"), f"connection {args.connection}"
        if mode is None:
            mode, used["margin_mode"] = conn.get("margin_mode"), f"connection {args.connection}"
    if lev is None:
        _print({"error": "give --leverage, or --connection to use its saved leverage"})
        sys.exit(2)
    buf = args.buffer
    if buf is None:
        buf, used["buffer_pct"] = (cfg["execution"].get("liquidation_buffer_pct", liquidation.DEFAULT_BUFFER_PCT),
                                   "config.yaml execution.liquidation_buffer_pct")
    venue = {"maintenance_margin_rate": args.mmr, "source": "you"} if args.mmr is not None else None
    slip = args.slippage if args.slippage is not None else cfg["execution"].get("max_slippage_pct", 0.2)
    res = liquidation.check(args.entry, args.stop, args.side, lev, mode or "isolated", buf,
                            venue=venue, slippage_pct=slip)
    _print({**res, "inputs_from": used, "slippage_pct": slip})


def cmd_order_delay(args) -> None:
    """Read-only: how long each live trade took from the signal to the order, split into your
    computer, waiting for you and the exchange, with how far price moved to the fill. It reads
    the trade journal only; it places nothing, changes no limit and touches no venue."""
    rows = trader._journal_rows()[0]
    out = leadtime.summary(rows, strategy=args.strategy, symbol=args.symbol)
    if out["overall"]["trades"] == 0:
        has_any = any(r.get("event") in ("opened", "closed") for r in rows)
        if args.strategy or args.symbol:
            out["next"] = ("No live trades with timing match that filter yet. Drop the filter to see "
                           "every market, or trade this one live (auto or ask) and it fills in.")
        elif has_any:
            out["next"] = ("Trades on record predate this measurement. New live entries and signal "
                           "exits (auto or ask) will be timed from now on.")
        else:
            out["next"] = ("No live trades yet. Connect a venue and switch a strategy to ask or auto "
                           "in the dashboard, and each live trade will be timed.")
    _print(out)


def cmd_risk(args) -> None:
    """How likely each account is to reach its loss floor, given the room left and how the
    deployed strategies actually trade. Report-only: it changes no limit and names no single
    number as the answer. It reads account balances, which means a call to each venue, the
    same read ``trading`` does."""
    cfg = state.load_config()
    t = trader.Trader(cfg)
    _print(floor_odds.reports(cfg, t, n_trades=args.trades, paths=args.paths))


def _refuse_unconfirmed_auto(connection: Optional[str]) -> None:
    """Auto without --confirm-auto stops here, whichever command asked for it."""
    conns = trader.Trader(state.load_config()).connections()
    c = conns.get(connection) if connection else (next(iter(conns.values())) if len(conns) == 1 else {})
    where = f"{(c or {}).get('exchange')} ({'TESTNET / demo money' if (c or {}).get('testnet') else 'REAL MONEY'})" \
        if c else "the chosen connection"
    _print({"error": f"Auto places orders on {where} without asking. Confirm with the user in the chat, "
                     f"then re-run with --confirm-auto."})
    sys.exit(2)


def _positive(text: str) -> float:
    v = float(text)
    if not 0 < v < math.inf:
        raise argparse.ArgumentTypeError("must be above zero")
    return v


def _count(text: str) -> int:
    v = int(text)
    if v < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return v


def cmd_odds(args) -> None:
    """Report only: the chance to pass an account's rules, or to be in profit, beside no edge."""
    cfg = state.load_config()
    typed = {k: v for k, v in {
        "target": args.target, "max_loss": args.max_loss, "daily_loss": args.daily_loss, "days": args.days,
        "min_days": args.min_days, "risk_sizes": args.risk_usd}.items() if v is not None}
    if args.strategy:
        spec.get(args.strategy)      # a wrong name says so
        runs = state.read_runs(args.strategy)
        if not runs:
            raise SystemExit(f"{args.strategy} has no saved backtest: run `opentradingagents backtest {args.strategy}` first.")
        latest = max(runs, key=lambda r: r.get("n", 0))
        lim = cfg["limits"]
        _print({"strategy": args.strategy, "run": latest.get("n"), **odds.report(
            floor_odds.trade_r_dated(latest.get("trades")), "backtest", n_trades=args.trades, paths=args.paths,
            **{"max_risk": lim.get("max_risk_per_trade_usd"), "daily_stop": lim.get("max_daily_loss_usd"), **typed})})
        return
    t = trader.Trader(cfg)
    names = list(t.connections())
    if not names:
        raise SystemExit("No connection yet. Add --strategy NAME to use its saved backtest, with --target and "
                         "--max-loss for an account with rules.")
    if args.connection and args.connection not in names:
        raise SystemExit(f"no connection called {args.connection}: you have {', '.join(names)}")
    reader = live_accounts.LiveAccountReader(t)
    reader.refresh_due([args.connection] if args.connection else None)
    room = {n: f for n, f in t.floors().items() if args.connection in (None, n)}
    _print(odds.reports(cfg, room, odds.collect(cfg, t), reader.public_snapshot(),
                        typed=typed, n_trades=args.trades, paths=args.paths))


# ---------------------------------------------------------------- paper accounts under a rule set

def _saw_results(tries, how: str) -> None:
    """A result on past data is a try, also when it is not a saved backtest: the test plan counts it."""
    for s, symbol in tries:
        state.journal("test_not_saved", **state.agent_tags(), strategy=s.name, how=how,
                      **{"try": {"strategy": s.name, "symbols": [symbol], "timeframe": s.timeframe,
                                 "fingerprint": s.fingerprint, "code": testplan.code_id(s)}})


def _paper_settings(args, cfg) -> dict:
    """The part of a paper account that is not its rule set, kept with it from the start."""
    return {"risk_pct": None, "risk_of": "start", "default_target_r": args.target_r,
            "warmup_bars": paper_account.WARMUP_BARS, "exits": cfg["execution"].get("exits")}


def cmd_paper_account(args) -> None:
    """A paper account under a rule set, several strategies on it. Paper only: no order, ever."""
    cfg = state.load_config()
    act = args.action
    if act == "rules":
        found, bad = [], []
        for x in paper_account.rule_sets():
            if "error" in x:
                bad.append(f"{x['name']}: {x['error']}")
                found.append(x)
                continue
            found.append({"name": x["name"], "file": x["file"], **{k: v for k, v in x["rules"].items() if k != "name"}})
        _print({"rule_sets": found, "folder": str(paper_account.RULE_DIRS[0]()),
                "says": f"{len(found) - len(bad)} rule sets. Use one with --rules NAME. Your own YAML files go in "
                        f"{paper_account.RULE_DIRS[0]()}." + (" Not usable: " + "; ".join(bad) if bad else "")})
        return
    if act == "status":
        ids = [args.id] if args.id else [a["id"] for a in paper_account.list_accounts()]
        damaged = [] if args.id else paper_account.damaged_accounts()
        if not ids and not damaged:
            _print({"accounts": [], "says": "No paper account yet. Start one with `paper-account start`."})
            return
        snaps = []
        for i in ids:
            try:
                snap = paper_account.account_status(i, refresh=not args.offline)
            except ValueError as e:      # one account that cannot be read does not hide the others
                if args.id:
                    raise
                snaps.append({"id": i, "error": str(e), "says": f"{i} could not be read: {e}."})
                continue
            snap.pop("events", None)
            if not args.trades:
                snap.pop("trade_list", None)
                snap.pop("curve", None)
            snaps.append(snap)
        _print({"accounts": snaps, "damaged": damaged,
                "says": " ".join([f"{s['id']}: {s['says']}" for s in snaps]
                                 + [f"The file of {d} is damaged." for d in damaged])})
        return
    if act == "stop":
        if not args.id:
            raise ValueError("say which paper account to stop: paper-account stop ID")
        acc = paper_account.stop_account(args.id)
        snap = paper_account.account_status(acc["id"], refresh=not args.offline)
        for k in ("events", "trade_list", "curve"):
            snap.pop(k, None)
        _print({"account": snap, "says": snap["says"]})
        return
    if not args.strategies:
        raise ValueError("give the strategies as --strategies NAME:SYMBOL ...")
    rule_sets = [paper_account.load_rules(n) for n in (args.rules or [])]
    if not rule_sets:
        raise ValueError("give a rule set with --rules NAME (see `paper-account rules`) or a YAML file")
    settings = {**_paper_settings(args, cfg), "risk_of": args.risk_of, "max_positions": args.max_positions}
    if act == "start":
        if len(rule_sets) != 1 or len(args.risk_pct) != 1 or len(args.fee_bps or [None]) != 1:
            raise ValueError("a forward account has one rule set, one --risk-pct and at most one --fee-bps")
        rules = rule_sets[0]
        if args.fee_bps:
            rules = paper_account.with_costs(rules, fee_bps=args.fee_bps[0])
        acc = paper_account.start_account(args.strategies, rules, {**settings, "risk_pct": args.risk_pct[0]},
                                          name=args.name)
        _print({"account": {k: acc[k] for k in ("id", "start_ts", "legs", "settings")},
                "rules": rules["name"], "start": paper_account._date(acc["start_ts"]),
                "says": f"Paper account {acc['id']} starts at the next bar open. It sends no order. Read it with "
                        f"`paper-account status {acc['id']}`; an open dashboard keeps it fresh."})
        return
    # replay
    if args.save:
        paper_account.replay_path(args.save)      # a name that cannot be used is said before the work
    split = paper_account.day_ms(args.split) if args.split else None
    specs = []
    for text in args.strategies:
        n, sym, fp = paper_account.parse_leg(text)
        specs.append({"strategy": n, "symbol": sym, "fingerprint": paper_account.pin_for(n, sym, fp)})
    if len({r["price_source"] for r in rule_sets}) > 1:
        raise ValueError("these rule sets read prices from different sources: replay them one at a time")
    # funding is read when any of the rule sets charges it; one that does not is not charged
    legs, notes = paper_account.build_legs(specs, {**rule_sets[0], "funding": any(r["funding"] for r in rule_sets)},
                                           refresh=not args.offline, exits_default=settings["exits"],
                                           with_funding=not args.no_funding)
    rep = paper_account.run_replays(legs, rule_sets, args.risk_pct, args.fee_bps or [None], settings,
                                    every_days=args.every, split_ts=split)
    rep["notes"] = notes
    _saw_results([(leg.s, leg.symbol) for leg in legs], "paper-account replay")
    if args.save:
        paper_account.save_replay(args.save, rep)
    if not args.runs:
        for res in rep["results"]:
            res.pop("runs", None)
    rep["table"] = paper_account.table(rep)
    rep["says"] = (f"{len(rep['results'])} replays of {len(legs)} strategies, paper only. Past data flatters a strategy "
                   f"that was picked on it, the start dates overlap so they are not independent tries, and some pass "
                   f"by luck. " + " ".join(x["says"] for x in rep["results"][:1]))
    _print(rep)


def cmd_paper_group(args) -> None:
    """Many solo paper accounts under one rule set. Paper only: no order, ever."""
    pg = paper_group
    cfg = state.load_config()
    act = args.action
    if act == "plan":
        if not args.name:
            raise ValueError("give the group a name with --name")
        if not args.rules:
            raise ValueError("give a rule set with --rules NAME (see `paper-account rules`) or a YAML file")
        rules = paper_account.load_rules(args.rules)
        if args.fee_bps is not None:
            rules = paper_account.with_costs(rules, fee_bps=args.fee_bps)
        src = rules["price_source"]
        if src != "hyperliquid" and not args.snapshot:
            raise ValueError(f"a paper group picks its markets on Hyperliquid, and this rule set reads prices from "
                             f"{src}: set price_source: hyperliquid, or give your own market list with --snapshot")
        settings = {**_paper_settings(args, cfg), "risk_pct": args.risk_pct, "max_positions": 1}
        snap = json.loads(Path(args.snapshot).read_text()) if args.snapshot else pg.fetch_snapshot()
        runs = pg.read_runs(Path(args.runs) if args.runs else state.home() / state.RUNS)
        folders = [Path(f).expanduser() for f in (args.sources or [str(d) for d in spec.strategies_dirs()])]
        must = [paper_account.parse_leg(text)[:2] for text in args.include or []]
        now = int(time.time() * 1000)

        def history_for(sym, tf):
            return len(pg.series(src, sym, tf, now, refresh=not args.offline)[0])
        plan = pg.make_plan(args.name, folders, rules, settings, snap, runs, args.markets_per_strategy, must,
                            args.tried_extra, history_for)
        if args.pace_days:
            paces = pg.pace(plan, days=args.pace_days, now_ms=now)
            for pr in plan["pairs"]:
                pr["pace"] = paces.get(pr["id"])
            plan["timing"] = {**pg.timing(plan, paces), "from": f"the last {args.pace_days} days of cached bars "
                                                                f"(past data, a guide to timing only)"}
        out = Path(args.out) if args.out else pg._dir() / "plans" / f"{paper_account._safe(args.name)}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(plan, indent=1, sort_keys=True))
        _print({"plan": str(out), "pairs": len(plan["pairs"]),
                "strategies": len({p["strategy"] for p in plan["pairs"]}),
                "markets": len({p["symbol"] for p in plan["pairs"]}),
                "left_out": plan["selection"]["left_out"], "timing": plan.get("timing"),
                "says": f"{len(plan['pairs'])} accounts planned, {len(plan['selection']['left_out'])} strategies left "
                        f"out with the reason. Nothing is started yet. Start it with "
                        f"`paper-group start --plan {out}`."})
        return
    if act == "start":
        if not args.plan:
            raise ValueError("give the plan: paper-group start --plan FILE")
        plan = json.loads(Path(args.plan).read_text())
        st = None
        if args.past_days:
            st = (int(time.time() * 1000) // pg.DAY_MS - int(args.past_days)) * pg.DAY_MS
        g = pg.start(plan, name=args.name, start_ts=st, past=bool(args.past_days))
        if args.past_days:   # results on past data are tests of these strategies, not a forward record
            _saw_results([(paper_account.load_pinned(p["strategy"], p["fingerprint"]), p["symbol"]) for p in g["pairs"]],
                         "paper-group on past days")
        _print({"group": g["id"], "start": paper_account._date(g["start_ts"]), "pairs": len(g["pairs"]),
                "left_at_start": g["left_at_start"], "label": g["label"],
                "says": f"Paper group {g['id']} is saved, {len(g['pairs'])} accounts. It sends no order. Keep it fresh "
                        f"with `paper-group refresh {g['id']} --loop`, in a process of its own: the dashboard only "
                        f"reads it."})
        return
    if act == "list":
        ids = pg.list_groups()
        _print({"groups": ids, "summaries": pg.summaries(),
                "says": f"{len(ids)} paper groups: {', '.join(ids)}." if ids else
                        "No paper group yet. Plan one with `paper-group plan --name NAME --rules RULES`."})
        return
    if not args.id:
        raise ValueError(f"say which group: paper-group {act} ID (see `paper-group list`)")
    if act == "stop":
        g = pg.stop(args.id)
        _print({"group": g["id"], "stopped_at": g["stopped_at"],
                "says": f"Paper group {g['id']} is stopped. Its last refresh stays readable."})
        return
    if act == "status":
        pg.read_group(args.id)      # a wrong name says so
        body = pg.page({"group": args.id, "per_page": str(args.top), "sort": args.sort,
                        **({"view": "strategy", "strategy": args.strategy} if args.strategy else {})})
        if "error" in body:
            raise ValueError(body["error"])
        body["says"] = (body.get("summary") or {}).get("says") or \
            f"{args.strategy}: {(body.get('strategy') or {}).get('label') or 'no label'}. " \
            f"{(body.get('strategy') or {}).get('label_why') or ''}".strip()
        _print(body)
        return
    # refresh: its own low-priority process, one at a time, only what is new
    if not args.no_nice:
        try:
            os.nice(pg.NICE)
        except (AttributeError, OSError):
            pass
    while True:
        try:
            out = pg.refresh(args.id, fetch_prices=not args.offline, force=args.force)
            msg = {"refresh": out["summary"]["refresh"], "says": out["summary"]["says"]}
        except pg.Busy as e:
            msg = {"skipped": str(e), "says": f"Skipped: {e}."}
        except (OSError, ValueError) as e:
            if not args.loop:
                raise
            msg = {"error": str(e), "says": f"This refresh failed ({e}); the next one is after the next candle close."}
        if not args.loop:
            _print(msg)
            return
        print(json.dumps(msg, default=str), flush=True)
        g = pg.read_group(args.id)
        if g.get("stopped_at") or not g["pairs"]:
            return
        now = time.time() * 1000
        nxt = max(pg.next_close(g, int(now)), g["start_ts"])
        time.sleep(max(30.0, (nxt - now) / 1000 + pg.AFTER_CLOSE_S))


def cmd_streak(args) -> None:
    """How long a losing streak is normal for one strategy, and what the long end of it costs
    at the risk per trade. Report-only: it changes no limit and switches nothing off. It reads
    the strategy's own trades (live, then paper, then backtest), not a venue."""
    s = spec.get(args.name)
    cfg = state.load_config()
    symbol = args.symbol   # none given: all its markets together, in the order the trades closed
    rep = losing_streak.for_strategy(s.name, symbol, cfg, risk_per_trade_usd=args.risk)
    if not rep.get("ok"):
        rep["next"] = (f"Backtest it first: opentradingagents backtest {s.name}"
                       + (f" --symbol {symbol or s.markets[0]}" if symbol or (s.markets and not s.is_universe) else ""))
    _print(rep)


# ---------------------------------------------------------------- which ideas pay off

def _paper_reader(cfg):
    """Paper results for ``ideas --paper``: the forward test's trade count and return."""
    def read(strategy, symbol):
        t = paper.track(strategy, symbol, cfg)
        return {"trades": t.get("trades"), "return_pct": (t.get("metrics") or {}).get("return_pct")}
    return read


def cmd_ideas(args) -> None:
    """Which kinds of ideas pass, from what is already on record; `ideas next` suggests a kind to
    test. Report only: it starts nothing and changes no setting."""
    cfg = state.load_config()
    rep = ideas.report(cfg=cfg, paper_reader=_paper_reader(cfg) if args.paper else None)
    if args.action == "next":
        out = ideas.suggest(rep, seed=args.seed, n=args.n, exclude=args.exclude or ())
        if not out["ok"]:
            out["error"] = out["says"] + " Run `opentradingagents backtest <name>` first."
        _print(out)
        return
    if not args.full:   # the per-strategy rows and the tag map are long: --full shows them
        rep = {**rep, "strategies": None, "labels": {k: v for k, v in rep["labels"].items() if k != "tag_map"},
               "hint": "Add --full for every strategy, how each was labelled, and the tag map."}
    _print(rep)


def cmd_trade(args) -> None:
    """Set how a running strategy trades. Keys and connections are dashboard-only."""
    if args.remove:
        if not args.connection:
            _print({"error": "--remove needs --connection: say which connection to take off the strategy"})
            sys.exit(2)
        _print({"removed": deployments.remove_from_entry(args.name, args.symbol, args.connection,
                                                         tags=state.agent_tags())})
        return
    if not args.mode:
        _print({"error": "give --mode off|ask|auto, or --remove --connection <name>"})
        sys.exit(2)
    if args.mode == "auto" and not args.confirm_auto:
        _refuse_unconfirmed_auto(args.connection)
    _print(dashboard.set_trade_settings(args.name, args.symbol, args.connection, args.mode, **state.agent_tags()))


def cmd_alerts(args) -> None:
    """Away alerts: status, a test, a channel on or off, its levels, the daily time.

    Nothing here takes an address or a token. They are secrets, set up by the user on the
    dashboard page only (Connections > Away alerts); an argument would put them in front of an
    agent and in the shell history. Every address shown is masked."""
    act, name = args.action, args.name
    if any("://" in str(x or "") or re.search(r"\d{5,}:[A-Za-z0-9_-]{20,}", str(x or "")) for x in (name, args.set)):
        _print({"error": "That looks like an address or a token. Those are secrets and are never typed "
                         f"here: the user adds a channel on {alerts.WHERE}. If one was pasted into a chat, "
                         "make a new one at the service and remove the old."})
        sys.exit(2)
    if act == "status":
        _print(alerts.status())
        return
    if act == "test":
        res = alerts.send_test(name)
        ok = sum(1 for t in res["tests"] if t["sent"])
        _print({**res, "says": (f"Test sent to {ok} of {len(res['tests'])} channel(s)." if res["tests"]
                                else f"No channels set up. The user adds one on {alerts.WHERE}.")})
        return
    if not name:
        _print({"error": f"give the channel name: opentradingagents alerts {act} NAME"})
        sys.exit(2)
    if act in ("on", "off"):
        res = alerts.set_channel(name, on=act == "on")
    elif act == "levels":
        if args.set is None:
            _print({"error": "give the levels to keep on: --set urgent,decisions (from "
                             + ", ".join(alerts.LEVELS) + "), or --set none"})
            sys.exit(2)
        want = {x.strip() for x in args.set.split(",") if x.strip() and x.strip() != "none"}
        bad = want - set(alerts.LEVELS)
        if bad:
            _print({"error": f"unknown level: {', '.join(sorted(bad))}. Use {', '.join(alerts.LEVELS)}"})
            sys.exit(2)
        res = alerts.set_channel(name, levels={lv: lv in want for lv in alerts.LEVELS})
    elif act == "daily":
        res = alerts.set_daily(name)
    _print(res)


def _until_epoch(text: str) -> int:
    """An end date for a watch: a plain epoch second, or YYYY-MM-DD (this computer's local
    midnight at the end of that day)."""
    s = str(text).strip()
    if re.fullmatch(r"\d{10,}", s):
        return int(s)
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if not m:
        raise ValueError("the end date is YYYY-MM-DD, for example 2027-01-15")
    y, mo, da = (int(x) for x in m.groups())
    return int(time.mktime((y, mo, da, 23, 59, 59, 0, 0, -1)))


def cmd_market_alert(args) -> None:
    """Tell me when: a plain-word price watch that never trades (dashboard/market_alerts.py).

    The agent turns the user's words into one of these. Examples:
      market-alert add --market SPY --above 800
      market-alert add --market BTC --down 5 --window 1d
      market-alert add --market ZEPH --up 10 --window 6h --repeat --quiet 2h
      market-alert check --market SPY --above 800
      market-alert list
      market-alert remove <id>
    """
    act = args.action
    try:
        if act == "list":
            _print(market_alerts.status())
            return
        if act == "clear":
            _print(market_alerts.clear_done())
            return
        if act == "remove":
            if not args.id:
                _print({"error": "give the watch id: market-alert remove ID (see list)"})
                sys.exit(2)
            _print(market_alerts.remove(args.id))
            return
        # add and check build the same body from the flags
        body: Dict = {"market": args.market, "source": args.source}
        picked = [(k, v) for k, v in (("above", args.above), ("below", args.below),
                                      ("up", args.up), ("down", args.down)) if v is not None]
        if len(picked) != 1:
            _print({"error": "choose exactly one of --above, --below, --up or --down"})
            sys.exit(2)
        kind, value = picked[0]
        body["kind"] = kind
        if kind in ("above", "below"):
            body["level"] = value
        else:
            body["percent"] = value
            if not args.window:
                _print({"error": "a move watch needs --window, e.g. --window 1d (1 hour to 7 days)"})
                sys.exit(2)
            body["window"] = args.window
        if args.repeat:
            body["repeat"] = True
            if args.quiet:
                body["quiet"] = args.quiet
        if args.until:
            body["until"] = _until_epoch(args.until)
        if act == "check":
            _print(market_alerts.check_now(body))
            return
        # act == "add"
        res = market_alerts.add(body, confirm_true=bool(args.confirm))
        _print(res)
        return
    except market_alerts.AlertError as e:
        _print({"error": str(e)})
        sys.exit(2)
    except ValueError as e:
        _print({"error": str(e)})
        sys.exit(2)


def cmd_kill(args) -> None:
    res = trader.Trader(state.load_config()).kill(True, **state.agent_tags())
    _print({**res, "says": "All trading is stopped until you press Resume trading in the dashboard."})


def _parse_duration(text: str) -> int:
    """A human duration into seconds: e.g. "8h", "30m", "90s", "1d". A plain number means hours.
    Must land between 1 minute and 30 days; anything shorter, longer or not a real number is refused,
    so a bad value can never shorten the stop to nothing."""
    s = str(text).strip().lower()
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    unit = s[-1:] if s and s[-1] in units else "h"
    num = s[:-1] if s and s[-1] in units else s
    try:
        val = float(num)
    except ValueError:
        raise ValueError(f"did not understand the duration {text!r}: use e.g. 30m, 8h or 1d")
    secs = val * units[unit]
    if not math.isfinite(secs):
        raise ValueError("the duration must be a real length of time, e.g. 30m, 8h or 1d")
    secs = int(round(secs))
    if secs < trader.STOP_ENTRIES_MIN_SECONDS or secs > trader.STOP_ENTRIES_MAX_SECONDS:
        raise ValueError("the duration must be between 1 minute and 30 days, e.g. 30m, 8h or 1d")
    return secs


def _positions_keep(n: int) -> str:
    if not n:
        return "no positions are open"
    return (f"{n} open position keeps its stop, target and exits" if n == 1
            else f"{n} open positions keep their stops, targets and exits")


def cmd_stop_entries(args) -> None:
    """Stop opening NEW positions account-wide. No confirm flag: it only lowers risk. Everything
    already open keeps its stop, target, trailing stop, time limit and exit signals. There is no
    command for the way back: allowing new trades is the user's step in the dashboard."""
    dur = None
    if args.for_:
        try:
            dur = _parse_duration(args.for_)
        except ValueError as e:
            _print({"error": str(e)})
            sys.exit(2)
    t = trader.Trader(state.load_config())
    try:
        res = t.set_stop_entries(True, dur, **state.agent_tags())
    except trader.TradeError as e:
        _print({"error": str(e)})
        sys.exit(2)
    n = len(t.positions())
    ends = (" Entries resume by themselves at " + trader._fmt_utc(res["until"]) + "."
            if res.get("until") else " Entries stay stopped until you press Allow new trades in the dashboard.")
    if res.get("kept"):
        says = (f"Already stopped until {trader._fmt_utc(res['until'])}; kept that later end "
                f"(a shorter one would let new trades open sooner). To allow new trades sooner, press "
                f"Allow new trades in the dashboard." if res.get("until") else
                "Already stopped until you press Allow new trades in the dashboard; kept.")
    else:
        says = f"New trades are stopped; {_positions_keep(n)}.{ends}"
    _print({**res, "open_positions": n, "says": says})


def cmd_scan(args) -> None:
    res = dashboard.scan_active(state.load_config())
    if not res["rows"] and not res["errors"]:
        _print({"active": [], "hint": "Nothing is active. Use `opentradingagents promote <strategy> --symbol <SYMBOL>`.",
                "written": [name for name in spec.discover()]})
        return
    _print({"errors": res["errors"],
            "active": [{k: r.get(k) for k in ("strategy", "symbol", "timeframe", "state", "price", "signal",
                                              "open_trade")} for r in res["rows"]],
            "recent_signals": res["signal_log"][:10]})


def cmd_activate(args) -> None:
    """The old name for sending a strategy to paper, kept so older instructions still work."""
    _print({"promoted": deployments.send_to_paper(args.name, args.symbol, tags=state.agent_tags())})


def cmd_deactivate(args) -> None:
    """The old name for discarding. A real position it holds is left to its stop at the
    exchange, because nothing is deciding for it any more."""
    _print({"discarded": deployments.discard(args.name, args.symbol, tags=state.agent_tags())})


def cmd_active(args) -> None:
    _print(deployments.listed(dashboard.watched()))


def _emit_review(report, text: bool) -> None:
    if text:
        sys.stdout.write(review.render_text(report) + "\n")
    else:
        _print(report)


def cmd_what_if(args) -> None:
    cfg = state.load_config()
    if getattr(args, "refresh", False):
        # fill the on-disk outcome cache now, politely, one market at a time. Never from the
        # trading loop; this is the user asking on the command line.
        whatif.refresh(cfg=cfg)
    report = whatif.build(strategy=args.strategy, symbol=args.symbol, connection=args.connection,
                          since=args.since, rule=args.rule, extra_slots=args.extra_slots, cfg=cfg,
                          account=_account_arg(args.account))
    _print(report)


def cmd_review(args) -> None:
    cfg = state.load_config()
    current = cfg.get("review") or {}

    if args.schedule is not None:
        if args.schedule == "__show__":
            _print({"review": review.validate_schedule(current)})
            return
        proposed = dict(current)
        proposed["every"] = args.schedule
        if args.interval_days is not None:
            proposed["interval_days"] = args.interval_days
        if args.weekday is not None:
            proposed["weekday"] = args.weekday
        if args.at is not None:
            proposed["at"] = args.at
        if args.timezone is not None:
            proposed["timezone"] = args.timezone
        if args.days is not None:
            proposed["days"] = args.days
        norm = review.validate_schedule(proposed)   # raises ValueError on bad input
        for k in ("every", "interval_days", "weekday", "at", "timezone", "days", "keep"):
            state.set_config_path(f"review.{k}", norm[k])
        _print({"review": norm,
                "note": "schedule updated. The review is read-only: it never places, closes "
                        "or changes any order, mode, limit or connection."})
        return

    if args.latest:
        report = review.latest()
        if report is None:
            _print({"error": "no review has been stored yet. Run `opentradingagents review` to make "
                             "one, or turn on a schedule with `review --schedule daily`."})
            return
        _emit_review(report, args.text)
        return

    report = review.build(days=(args.days if args.days is not None else 7), since=args.since,
                          connection=args.connection, strategy=args.strategy,
                          account=_account_arg(args.account))
    _emit_review(report, args.text)


def cmd_lessons(args) -> None:
    """The short list of what past work taught, read before building the next strategy, or change it.

    No flag lists; --add/--edit/--remove change it. The listing wraps the lessons in a notice that
    they are notes, not instructions, and never change limits, trading modes, permissions or rules."""
    if args.add is None and args.edit is None and (args.about is not None or args.strategy is not None):
        raise ValueError("--about and --strategy go with --add or --edit")
    if args.add is not None:
        _print(lessons.add(args.add, about=args.about, strategy=args.strategy))
    elif args.edit is not None:
        lesson_id, text = args.edit
        kw = {"about": args.about} if args.about is not None else {}
        if args.strategy is not None:
            kw["strategy"] = args.strategy
        _print(lessons.edit(lesson_id, text, **kw))
    elif args.remove is not None:
        _print(lessons.remove(args.remove))
    else:
        _print(lessons.load())


def cmd_dashboard(args) -> None:
    state.init_config()
    cfg = state.load_config()
    remote_opts = None
    if args.remote:
        from . import remote
        rs = remote.settings(cfg)
        port = args.remote_port or rs["port"]
        if port == args.port:
            _print({"error": "--remote-port must differ from --port: the remote link has its own listener"})
            sys.exit(2)
        remote_opts = {"port": port, "public_host": remote.clean_public_host(args.public_host or rs["public_host"]),
                       "tunnel": not args.no_tunnel,
                       "cloudflared": remote.find_cloudflared(args.cloudflared) if args.cloudflared else None}
    dashboard.serve(cfg, args.host, args.port, args.open, remote_opts)


def cmd_access_code(args) -> None:
    """The current access code for the remote link, when it changes and until when it works.
    Printed here and nowhere else: never in a log, a URL or the journal."""
    from . import remote
    st = remote.status()
    out = {"link": st["link"], **remote.code_info(), "says": st["says"],
           "new_sign_in_gets": st["new_sign_in_gets"]}
    if not st["running"]:
        out["note"] = "remote access is not running. Start it with `opentradingagents dashboard --remote`."
    if st["new_browsers_wait_seconds"]:
        out["new_browsers_wait_seconds"] = st["new_browsers_wait_seconds"]
    _print(out)


def cmd_remote(args) -> None:
    """What the remote link may do, or lower it. The command line can only lower: raising is done
    by the user on the dashboard page with their own passphrase, which no command takes, sets or
    clears."""
    from . import remote
    who = state.agent_source()
    if args.end_sessions:
        _print({"ended_sessions": remote.end_all_sessions(who),
                "note": "every browser signed in over the remote link must enter a new code, and codes given out before now no longer work"})
        return
    if args.access is None and args.keys is None:
        _print(remote.status())
        return
    try:
        remote.lower_from_cli(args.access, None if args.keys is None else args.keys == "on", who)
    except remote.RemoteError as e:
        _print({"error": str(e)})
        sys.exit(2)
    _print({**remote.status(), "note": "applies at once, also to browsers already signed in"})


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="opentradingagents", description="Run portable trading strategies from any coding agent.")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}",
                   help="print the version and exit")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_):
        sp = sub.add_parser(name, help=help_)
        sp.set_defaults(fn=fn)
        return sp

    sp = add("init", cmd_init, "create ~/.opentradingagents/config.yaml with default hard limits")
    sp.add_argument("--force", action="store_true")
    sp = add("list", cmd_list, "list strategies")
    sp.add_argument("--sources", action="store_true", help="list candle sources instead")
    sp.add_argument("--inputs", action="store_true",
                    help="the inputs a strategy can read beside price, and which sources have them")
    sp.add_argument("--universes", action="store_true",
                    help="list the named lists of markets for a pooled backtest instead")
    sp = add("show", cmd_show, "show one strategy")
    sp.add_argument("name")
    sp = add("validate", cmd_validate, "validate strategy folders")
    sp.add_argument("names", nargs="*")

    sp = add("backtest", cmd_backtest, "backtest a strategy")
    sp.add_argument("name")
    sp.add_argument("--symbol")
    sp.add_argument("--symbols",
                    help="A,B,C: test a single-market rule on each market and judge the pooled "
                         "result; for a strategy that ranks markets against each other, its markets")
    sp.add_argument("--universe", metavar="LIST",
                    help="a pooled run over a named list of markets (see `list --universes`)")
    sp.add_argument("--all-markets", action="store_true",
                    help="a pooled run over every market in the strategy's markets:")
    sp.add_argument("--bars", type=int, default=3000)
    sp.add_argument("--until", type=_until_arg, metavar="YYYY-MM-DD",
                    help="use only candles closed before this day (UTC): the newer prices stay unseen")
    sp.add_argument("--data", help="a source name (see `opentradingagents list --sources`), csv:<path> or -")
    sp.add_argument("--param", action="append", help="override a param, e.g. --param fast=12")
    sp.add_argument("--venue", help="charge this venue's usual costs: a venue name or one of your "
                                    "connections (default: the venue it trades on, else execution.venue, "
                                    "else your only connected venue)")
    sp.add_argument("--fee-bps", type=float, default=None,
                    help="fee per side in bps, in place of the venue's. 0 runs with no fee")
    sp.add_argument("--slippage-bps", type=float, default=None,
                    help="slippage per side in bps, in place of the venue's. 0 runs with none")
    sp.add_argument("--stop-slippage-bps", type=float, default=None,
                    help="slippage of a stop exit in bps, in place of your measured stop fills or the "
                         "slippage of the other fills")
    sp.add_argument("--funding-bps", type=float, default=None,
                    help="a flat perpetual funding in bps per 8 hours, in place of the venue's settled "
                         "history; positive means longs pay shorts, pro-rated by the time held. 0 runs "
                         "with no funding. Left out: the venue's own history, else a named stand-in, else "
                         "a stated typical rate")
    sp.add_argument("--open-stop-cost", type=_open_stop_arg, default=None, metavar="R",
                    help="for a stock that trades 24/7: the extra loss, in R, of a stop hit in the candle that "
                         "holds the US market's open, in place of execution.open_stop_extra_r in your config "
                         "(0.25). off charges none. Nothing else is touched")
    sp.add_argument("--write", action="store_true", help="write backtest.json into the strategy folder")
    sp.add_argument("--trades", action="store_true", help="include the trade list")
    sp.add_argument("--changed", action="append", metavar="LINE",
                    help="what changed since the last try, in plain words (repeatable)")
    sp.add_argument("--no-record", action="store_true",
                    help="do not add this run to the history. It still counts as a try")
    sp.add_argument("--plan", action="store_true",
                    help="run what the strategy's test plan says: its market, history, source, costs, exits and "
                         "holdout. A typed setting that differs is refused")
    sp.add_argument("--trials", type=int, metavar="N",
                    help="set how many ideas were tried by hand, for the deflated Sharpe, "
                         "overriding both counts (default: the distinct versions on distinct "
                         "markets as the strict end, the distinct strategies as the lenient end)")
    sp.add_argument("--holdout", type=float, metavar="PCT",
                    help="carve the last PCT%% of bars off as an untouched final slice, "
                         "reported separately; the usual split runs on the rest")
    sp.add_argument("--time-limit", metavar="BARS|DURATION",
                    help="close a trade after this many bars (or a duration like 2d) if neither stop nor "
                         "target hit; 'off' switches the strategy's own time limit off for this run")
    sp.add_argument("--random-entry", nargs="?", const=500, type=int, metavar="RUNS",
                    help="also run a random-entry baseline (default 500 runs) to test whether the "
                         "entry signal adds anything beyond the stops, holding times and costs")
    sp.add_argument("--random-entry-seed", type=int, default=0,
                    help="seed for the random-entry baseline so it is reproducible (default 0)")
    sp.add_argument("--nearby", action="store_true",
                    help="also check nearby settings: nudge each numeric parameter by -20/-10/+10/+20%% "
                         "one at a time and report how many neighbours still make money at half the "
                         "steadiness or better. Report-only robustness check, not an optimiser; it "
                         "never names a best setting and never changes the verdict")
    sp.add_argument("--event-compare", dest="event_compare", action="store_true",
                    help="also run the same data with and without the event pause (the suggested window when "
                         "none is on) and report both, and what the held entries would have made; report only")
    sp.add_argument("--why-few", action="store_true",
                    help="also show a report-only funnel of where the candles went: how many were "
                         "warm-up or the final bar, spent in a trade, flat and held, and of the entry "
                         "signals that came, how many became a trade or were refused and why. It never "
                         "changes the verdict and records no extra run; off by default because it makes "
                         "the backtest slower")
    sp.add_argument("--trail", metavar="ACTIVATION_R:DISTANCE_R",
                    help="trail the stop DISTANCE_R stop-distances behind the best close once the trade is "
                         "ACTIVATION_R in profit, e.g. 1.0:0.5; 'off' switches the strategy's own trail off")
    sp.add_argument("--wf-blocks", type=int, default=5, metavar="K",
                    help="walk-forward: how many later test blocks to report the fixed rule over (default 5)")
    sp.add_argument("--wf-min-gap", type=int, default=1, metavar="BARS",
                    help="smallest embargo gap before each walk-forward block, in bars; the gap is the "
                         "larger of this and the strategy's typical holding time (default 1)")
    sp.add_argument("--no-walk-forward", action="store_true",
                    help="skip the walk-forward report")
    sp.add_argument("--oos-gap", default="0", metavar="BARS|auto",
                    help="embargo gap between the in-sample and out-of-sample parts; 'auto' sizes it from "
                         "the typical holding time. Default 0 keeps older runs comparable")

    sp = add("auto-ideas", cmd_auto_ideas, "your agent writes one new idea on a schedule while the dashboard is open, the "
                                          "app tests it with costs, and never goes further than paper. Off by default")
    sp.add_argument("action", nargs="?", default="status",
                    choices=("status", "on", "off", "pause", "resume", "run", "first-run", "settings", "list", "show", "lesson", "how"),
                    help="after the user's yes in the chat: on, off, pause, resume, run (one now), settings, first-run start (5 ideas, one "
                         "after the other). To read: status, list, show NUMBER (one idea in full), how, first-run. lesson ID --act changes a lesson")
    sp.add_argument("target", nargs="?", help="with show: the number of an idea; with lesson: its id; with first-run: start, stop, more "
                                              "(5 further ideas) or not-now")
    sp.add_argument("--yes", action="store_true", help="with first-run start: the user said yes in the chat. Without it, it only says what it uses")
    sp.add_argument("--over-limit", action="store_true", help="with first-run more: the user said yes to going over today's limit, for this run only")
    sp.add_argument("--learned", action="store_true", help="what it learned: lessons with their proof, parked ideas, three measures")
    sp.add_argument("--blocks", nargs="?", const="", metavar="WORD", help="the building blocks an idea is made of, all or those with a word")
    sp.add_argument("--kind", choices=("reason", "exit", "state", "tool", "data"), help="with --blocks: one kind")
    sp.add_argument("--prompt", action="store_true", help="with show: also the exact question it was asked with")
    sp.add_argument("--seed", type=int, help="with run: the random number of an earlier idea, to draw the same way again")
    sp.add_argument("--act", choices=("edit", "mute", "unmute", "delete"), help="with lesson: what to do")
    sp.add_argument("--text", help="with lesson --act edit: the new words")
    sp.add_argument("--who", choices=auto_ideas.WHO, help="who picks: agent (by what fits and what is known), random (among what fits) or "
                                                         "mine (within what the user chose, below)")
    for flag, what in (("--families", "kinds of idea: " + ", ".join(auto_ideas.FAMILIES)), ("--reasons", "reasons, by their id in --blocks"),
                       ("--tools", "tools, by their id in --blocks"), ("--data", "data beside price, by its id in --blocks")):
        sp.add_argument(flag, metavar="LIST", help=f"with --who mine: {what}. \"\" for any")
    sp.add_argument("--only-markets", dest="only_markets", metavar="LIST", help="with --who mine: crypto,stocks,commodities. \"\" for any")
    sp.add_argument("--hold", choices=(*auto_ideas.HOLDS, "any"), help="with --who mine: how long a trade lasts")
    sp.add_argument("--words", help="with --who mine: the idea in the user's own words. It is a wish, never a rule")
    sp.add_argument("--account", metavar="CONNECTION", help="whose goal, room and costs count. \"\" for the one that trades")
    sp.add_argument("--mix", choices=auto_ideas.MIX, help="new ideas, a mix, or make better what runs")
    sp.add_argument("--blocks-max", dest="blocks_max", type=int, choices=(1, 2, 3), help="most tools, states and data one idea may combine")
    sp.add_argument("--side", choices=auto_draft.SIDES, help="long, short or both")
    sp.add_argument("--test-markets", dest="test_markets", type=int, choices=auto_ideas.TEST_MARKETS,
                    help="how many markets each idea is tested on. Only more works here: fewer is set on the dashboard page")
    learns = ", ".join(k for k, *_ in auto_ideas.SOURCES)
    sp.add_argument("--learn-from", dest="learn_from", metavar="LIST", help=f"what an idea may learn from, switched on: {learns}")
    sp.add_argument("--not-from", dest="not_from", metavar="LIST", help="the same, switched off (the goal always counts)")
    sp.add_argument("--every", type=int, choices=auto_ideas.HOURS, metavar="HOURS", help="one idea every 2, 4, 8 or 24 hours")
    sp.add_argument("--markets", metavar="LIST", help="which markets it rotates through: crypto,stocks,commodities")
    sp.add_argument("--max-per-day", type=int, choices=auto_ideas.PER_DAY, metavar="N", help="most ideas a day: 4, 8 or 12")
    sp.add_argument("--model", help="the model's own id; empty (\"\") for the agent's default")
    sp.add_argument("--to-paper", choices=("on", "off"), help="put a pass on paper by itself. Only off works here: "
                                                             "switching it on is the user's own, on the dashboard page")
    sp.add_argument("--second-build", dest="second_build", choices=("on", "off"), help="check each pass with a second build from its words only: one "
                                                                                       "more question to your agent, or two. On by default")
    for k, what in (("trades_min", "fewest trades"), ("sharpe_min", "lowest Sharpe"), ("profit_factor_min", "lowest profit factor"),
                    ("max_drawdown_pct", "deepest drop in percent"), ("oos_min", "least return of the newest part in percent")):
        sp.add_argument("--" + k.replace("_", "-"), type=float, metavar="N",
                        help=f"the bar: {what}. Only stricter here; a looser bar is set on the dashboard page")
    sp.add_argument("--before", metavar="TRIED:PASSED", help="with settings, while the list is empty: ideas tried another "
                                                             "way before, added to the count, e.g. 120:6")
    sp.add_argument("--before-number", type=int, metavar="N", help="with list: ideas with a lower number")
    sp.add_argument("--limit", type=int, default=20, help="with list and --blocks: how many")

    sp = add("goal", cmd_goal, "how much to make on an account, beside what can still be lost there (its own limit)")
    sp.add_argument("--connection", help="which account (default: the one Auto ideas aims at, else the one that trades)")
    sp.add_argument("--make", type=float, metavar="DOLLARS", help="after the user's yes: how much to make, counted from its start")
    sp.add_argument("--clear", action="store_true", help="take the amount away: the goal is then to grow")

    sp = add("idea-test", cmd_idea_test, "ask the judge of Auto ideas about a strategy: several markets together, with costs, against "
                                         "the goal. The newest six months stay sealed; it starts nothing")
    sp.add_argument("name")
    sp.add_argument("--symbols", metavar="A,B,C", help="the markets (default: those in its strategy.md)")
    sp.add_argument("--data", help="price source (default: its own)")
    sp.add_argument("--bars", type=int, help="candles before the sealed months (default: as Auto ideas does)")
    sp.add_argument("--connection", help="whose goal and costs (default: the one Auto ideas aims at)")
    sp = add("second-build", cmd_second_build, "does the code do what its words say? Your agent builds the strategy once more from the words "
                                               "only, and the app compares the two on the same candles. It only informs")
    sp.add_argument("name", nargs="?")
    sp.add_argument("--symbol", metavar="X", help="one market (default: those of its last test)")
    sp.add_argument("--yes", action="store_true", help="the user said yes in the chat. Without it, it only says what it uses and sends")
    sp.add_argument("--show", action="store_true", help="the last result of this strategy, and whether one is being made")
    sp.add_argument("--code", action="store_true", help="with the second code, as text to read. It is no strategy and never runs by itself")
    sp.add_argument("--prompt", action="store_true", help="with the exact question it was asked with")
    sp.add_argument("--stop", action="store_true", help="end the one that is being made")
    sp = add("sceptic", cmd_sceptic, "the sceptic check (off by default): facts against a strategy, a brief for a "
                                     "different reviewer, its verdict, where it stands, and the setting")
    sp.add_argument("action", choices=["facts", "brief", "record", "status", "setting"])
    sp.add_argument("name", nargs="?")
    sp.add_argument("--symbol")
    sp.add_argument("--no-reruns", dest="no_reruns", action="store_true",
                    help="facts from the record only, no reruns (the reruns are never recorded as tries)")
    sp.add_argument("--max-seconds", dest="max_seconds", type=float,
                    help=f"time budget for the reruns (default {sceptic.MAX_SECONDS:g})")
    sp.add_argument("--verdict", choices=list(sceptic.VERDICTS), help="for record: pass, fix or reject")
    sp.add_argument("--reason", action="append", help="for record: a reason it is wrong (repeatable, at least one)")
    sp.add_argument("--next-test", dest="next_test", help="for record: the single test most likely to prove it wrong")
    sp.add_argument("--reviewer", help="for record: the reviewer's name (default: the agent name in force)")
    sp.add_argument("--reviewer-model", dest="reviewer_model", help="for record: the model the reviewer runs on")
    sp.add_argument("--wrong-if-met", dest="wrong_if_met", choices=list(sceptic.WRONG_IF),
                    help="for record: was the strategy's own Wrong if met by the numbers")
    sp.add_argument("--mode", choices=list(sceptic.MODES), help="for setting: off, advice or required (stricter only)")
    sp.add_argument("--before", action="append", choices=list(sceptic.STEPS),
                    help="for setting: the steps a required check holds (repeatable; adding steps only)")

    sp = add("test-plan", cmd_test_plan, "write down and lock what will be tested before the first backtest, show "
                                         "it, or the setting (off by default)")
    sp.add_argument("action", choices=["lock", "show", "setting"])
    sp.add_argument("name", nargs="?")
    sp.add_argument("--idea", help="lock: the idea in one or two sentences (default: the description in strategy.md)")
    sp.add_argument("--why", help="lock: why it should make money")
    sp.add_argument("--wrong-if", dest="wrong_if",
                    help="lock: what would prove it wrong, with a number (default: Wrong if in strategy.md)")
    sp.add_argument("--try", dest="tries", action="append", metavar="PARAM=A,B,C",
                    help="lock: every value of a setting that will be tried (repeatable; all combinations count)")
    sp.add_argument("--change", help="lock: what changed and why, for a plan after an earlier one")
    sp.add_argument("--symbol", action="append", help="lock: a market tested on its own (repeatable)")
    for flag in ("--symbols", "--universe", "--data", "--venue", "--time-limit", "--trail"):
        sp.add_argument(flag, help="lock: as in backtest")
    sp.add_argument("--all-markets", action="store_true", help="lock: as in backtest")
    sp.add_argument("--bars", type=int, default=3000, help="lock: as in backtest")
    sp.add_argument("--until", type=_until_arg, metavar="YYYY-MM-DD", help="lock: as in backtest")
    for flag, default in (("--fee-bps", None), ("--slippage-bps", None), ("--stop-slippage-bps", None),
                          ("--funding-bps", None), ("--holdout", None)):
        sp.add_argument(flag, type=float, default=default, help="lock: as in backtest")
    sp.add_argument("--open-stop-cost", type=_open_stop_arg, default=None, metavar="R", help="lock: as in backtest")
    sp.add_argument("--oos-gap", default="0", help="lock: as in backtest")
    sp.add_argument("--mode", choices=list(testplan.MODES),
                    help="setting: off, advice or required. Stricter only; looser is the user's step on the page")
    sp.set_defaults(random_entry=None)

    sp = add("late-signals", cmd_late_signals, "show or set what happens to an entry signal missed while the app was "
                                               "off or asleep: enter (default), ask or skip")
    sp.add_argument("--set", choices=list(late_signal.CHOICES),
                    help="enter, ask or skip. Stricter only (toward skip); looser is the user's step on the page")

    sp = add("signal", cmd_signal, "compute the current signal (no orders)")
    sp.add_argument("name")
    sp.add_argument("--symbol", required=True)
    sp.add_argument("--data", help="a source name (see `opentradingagents list --sources`), csv:<path> or -")
    sp.add_argument("--position", default="flat", choices=["flat", "long", "short"])
    sp.add_argument("--param", action="append")

    sp = add("practice", cmd_practice, "a practice run before going live: the exact order the real "
                                       "account would place for the next signal, and every check it "
                                       "goes through. Sends nothing")
    sp.add_argument("name")
    sp.add_argument("--symbol", required=True)
    sp.add_argument("--connection", help="which connection to check against (needed only when "
                                         "several are set up)")

    sp = add("trade", cmd_trade, "set trading for an active strategy: off | ask | auto (keys only in the dashboard)")
    sp.add_argument("name")
    sp.add_argument("--symbol", required=True)
    sp.add_argument("--mode", choices=["off", "ask", "auto"],
                    help="off | ask | auto for this connection (adds it if new)")
    sp.add_argument("--connection", help="connection name (defaults to the current or only one)")
    sp.add_argument("--remove", action="store_true",
                    help="take --connection off the strategy (refused while it holds a position)")
    sp.add_argument("--confirm-auto", action="store_true", help="required for auto, after the user confirmed")

    sp = add("profile", cmd_profile, "what onboarding learned about this user; --set to record it")
    sp.add_argument("--set", action="append", metavar="KEY=VALUE",
                    help='e.g. --set goal="grow a small account" --set goal_kind=trade '
                         "--set experience=some --set venues=binance,fortell "
                         "--set risk_per_trade_usd=10 --set rules=sharpe_min:1.2,trades_min:40. "
                         "goal_kind is learn, test or trade and shapes which questions apply. "
                         "Money answers can only tighten a limit, like limits --set; the floor is "
                         "set in the dashboard")
    sp.add_argument("--questions", action="store_true",
                    help="include the questions themselves, with their options")
    sp = add("limits", cmd_limits, "show the hard limits, or set them to what the user chose")
    sp.add_argument("--set", action="append", metavar="KEY=VALUE",
                    help="e.g. --set max_risk_per_trade_usd=1 --set max_daily_loss_usd=2")
    sp = add("size-rule", cmd_size_rule,
             "show or set the trade size while losing: same (off), or smaller once part of the loss limit is used")
    sp.add_argument("--mode", choices=size_rule.MODES,
                    help="smaller risks less while losing; same (off) and bigger are chosen on the dashboard page")
    sp.add_argument("--step", action="append", metavar="FROM:SIZE",
                    help=f"from this %% of the loss limit used, this %% of the usual risk; up to {size_rule.MAX_STEPS}, "
                         f"e.g. --step 50:50 --step 75:25")
    sp.add_argument("--now", action="store_true", help="also read each account and say what a new trade would risk")
    sp = add("switch-off", cmd_switch_off,
             "show or set the rule that switches a live strategy to off when it crosses it")
    sp.add_argument("name", nargs="?")
    sp.add_argument("--symbol")
    sp.add_argument("--connection", help="which live venue, when it trades on more than one")
    sp.add_argument("--set", action="append", metavar="KEY=VALUE",
                    help="e.g. --set max_drawdown_usd=50 --set max_losing_streak=4 "
                         "--set min_win_rate_pct=35 --set min_win_rate_after=20 (null removes one)")
    sp.add_argument("--clear", action="store_true", help="remove this strategy's own rule")
    sp = add("weights", cmd_weights,
             "show or set strategy weights: a weak live strategy risks less per trade, by its own live results")
    sp.add_argument("--on", action="store_true", help="switch it on")
    sp.add_argument("--off", action="store_true", help="switch it off (the user's own step, on the dashboard page)")
    sp.add_argument("--floor", type=float, metavar="PCT", help="the lowest weight, in %% of the usual risk; lower only")
    sp.add_argument("--max", type=float, metavar="PCT", help="the highest weight, 100 at most from here; lower only")
    sp.add_argument("--cap", type=float, metavar="PCT", help="hold one strategy at or under this %% of the usual risk")
    sp.add_argument("--remove-cap", action="store_true", help="remove a cap (the user's own step, on the dashboard page)")
    sp.add_argument("--strategy", help="only this strategy, or the one to cap")
    sp.add_argument("--symbol")
    sp.add_argument("--connection")
    sp = add("promote", cmd_promote, "send a strategy to paper, or to real money at a venue")
    sp.add_argument("name")
    sp.add_argument("--symbol", required=True)
    sp.add_argument("--to", choices=["paper", "live"], default="paper")
    sp.add_argument("--venue", help="the connection to trade on (real money only)")
    sp.add_argument("--account")
    sp.add_argument("--approval", choices=["ask", "auto"], default="ask",
                    help="ask before every order, or let it trade on its own")
    sp.add_argument("--anyway", action="store_true",
                    help="go live even though the forward test is not ready yet")
    sp.add_argument("--switch-off", dest="switch_off", action="append", metavar="KEY=VALUE",
                    help="a switch-off rule the user chose, set with it (see `switch-off`)")
    sp.add_argument("--confirm-auto", action="store_true", help="required for --approval auto, after the user confirmed")

    sp = add("version-diff", cmd_version_diff,
             "what changed in a running strategy's files since the version it is locked to")
    sp.add_argument("name")
    sp.add_argument("--symbol", required=True)
    sp.add_argument("--venue", help="the live row at this venue (default: the paper row)")
    sp = add("version-switch", cmd_version_switch,
             "make a running strategy trade its edited files (paper restarts its record; live is checked)")
    sp.add_argument("name")
    sp.add_argument("--symbol", required=True)
    sp.add_argument("--venue", help="switch the live row at this venue (default: the paper row)")
    sp.add_argument("--confirm-switch", action="store_true", help="required, after the user said yes")
    sp.add_argument("--anyway", action="store_true",
                    help="live only: switch although the backtest or the paper record of this version is not "
                         "there yet, after the user read that")
    sp = add("version-lock", cmd_version_lock,
             "whether running strategies stay on the version they started with (on by default)")
    sp.add_argument("--on", action="store_true", help="lock every row that follows the files to them as they are now")
    sp.add_argument("--off", action="store_true", help="paper follows the files again (live needs --confirm-switch)")
    sp.add_argument("--confirm-switch", action="store_true",
                    help="with --off while anything runs live, after the user said yes")

    sp = add("news-check", cmd_news_check, "the optional news check before paper or live: what to look for, "
                                           "or record what you found")
    sp.add_argument("name")
    sp.add_argument("--symbol", required=True)
    sp.add_argument("--step", choices=list(newsgate.STEPS), help="default: the next step this market would take")
    sp.add_argument("--result", choices=list(newsgate.RESULTS),
                    help="clear: nothing found that makes the backtest misleading | concern: something was")
    sp.add_argument("--decision", choices=list(newsgate.DECISIONS),
                    help="for a concern the agent decides: go on, wait and look again, or reject")
    sp.add_argument("--reason", help="why, in plain words (needed for a concern)")
    sp.add_argument("--source", action="append", metavar='"URL | title | date | by publisher"',
                    help="where you looked (repeatable, at least one)")
    sp.add_argument("--recheck-hours", dest="recheck_hours", type=float,
                    help="with --decision wait: when to look again (default 24)")
    sp.add_argument("--no-start", dest="no_start", action="store_true",
                    help="only record the check; do not start paper on a yes")
    sp = add("news-sources", cmd_news_sources, "the news check's source rule (off by default): two independent "
                                               "sources or one official one. Show it, switch it on, or test addresses")
    sp.add_argument("--two", action="store_true", help="need two sources from now on (back to one is done on the page)")
    sp.add_argument("--remove-official", dest="remove_official", action="append", metavar="SITE",
                    help="take a site off the official list (adding one is done on the page)")
    sp.add_argument("--check", action="append", metavar='"URL | title | date | by publisher"',
                    help="say whether these sources would confirm a finding (repeatable); records nothing")
    sp = add("news-checks", cmd_news_checks, "the news checks on record")
    sp.add_argument("name", nargs="?")
    sp.add_argument("--last", type=int, default=20)
    sp.add_argument("--held-back", dest="held_back", action="store_true",
                    help="also show what the strategies still held back would have done on paper since")
    sp = add("sources", cmd_sources, "data sources: list them, or switch an outside one on/off, "
                                     "give it a contact, or test it")
    sp.add_argument("--on", metavar="ID", help="switch this outside source on (e.g. sec-edgar)")
    sp.add_argument("--off", metavar="ID", help="switch this outside source off")
    sp.add_argument("--test", metavar="ID", help="run one small request to check this source")
    sp.add_argument("--contact", help="a contact to send to the source (SEC EDGAR); sent only there, "
                                      "never read from git, the environment or a profile")
    sp.add_argument("--says", help="a note recorded with the change")

    sp = add("filings", cmd_filings, "recent SEC filings for a US stock, in plain words (SEC EDGAR "
                                     "must be on)")
    sp.add_argument("symbol")
    sp.add_argument("--days", type=int, default=30, help="how many days back to list (default 30)")

    sp = add("events", cmd_events, "the event calendar: next and past scheduled US releases (CPI, jobs, Fed), "
                                   "coverage, and a refresh from the official feeds")
    sp.add_argument("--next", type=int, default=10, help="how many upcoming events (default 10)")
    sp.add_argument("--past", type=int, default=0, help="also the last N past events")
    sp.add_argument("--kind", action="append", choices=list(events.KINDS), help="only this kind (repeatable)")
    sp.add_argument("--coverage", action="store_true", help="only what the calendar covers, per kind")
    sp.add_argument("--refresh", action="store_true",
                    help="read the official feeds of the sources switched on in Data; past dates never change")
    sp.add_argument("--source", choices=["us-events-fed", "us-events-bls"], help="with --refresh: only this one")

    sp = add("event-pause", cmd_event_pause, "show or change the event pause: no new entries around scheduled "
                                              "events (off by default; your agent may only make it stricter)")
    sp.add_argument("--on", action="store_true", help="switch it on (the suggested window is 4 h before, 1 h after)")
    sp.add_argument("--off", action="store_true", help="switch it off (the person's choice: on the dashboard page)")
    sp.add_argument("--kinds", help=f"comma list of {', '.join(events.KINDS)}")
    sp.add_argument("--before", type=float, help="hours before the event")
    sp.add_argument("--after", type=float, help="hours after the event")
    sp.add_argument("--classes", help="'all', or a comma list of asset classes, e.g. crypto,us_equity")
    sp.add_argument("--clear", action="store_true", help="remove the setting (refused when it weakens any pause)")

    sp = add("screen", cmd_screen, "markets worth TESTING a strategy on, with why each is in or out "
                                   "(not what to buy)")
    sp.add_argument("--source", help="a candle source's own market list: phoenix, hyperliquid, tradexyz, "
                                     "pacifica, jupiter-perps, or your own with markets()")
    sp.add_argument("--universe", help="a named list (see list --universes)")
    sp.add_argument("--symbols", help="A,B,C: markets you name")
    sp.add_argument("--candles", help="the candle source for daily candles (default: --source, or the "
                                      "list's source_hint)")
    sp.add_argument("--class", dest="asset_class", help="stocks, etfs, crypto, commodities, fx (comma list)")
    sp.add_argument("--preset", help="a named set of rules (see screen --presets)")
    sp.add_argument("--rule", action="append", metavar="MEASURE>=N",
                    help="add or replace a rule, in quotes, e.g. --rule 'cost_share<=0.2' (repeat for more)")
    sp.add_argument("--no-rule", dest="no_rule", action="append", metavar="MEASURE",
                    help="drop the preset's rules on a measure")
    sp.add_argument("--venue", help="charge this venue's costs (as backtests do); without it the usual "
                                    "cost is assumed and the answer says so")
    sp.add_argument("--max", type=int, default=80,
                    help="screen at most this many markets, in alphabetical order (default 80, at most 150)")
    sp.add_argument("--order-usd", dest="order_usd", type=float,
                    help="your usual position in US dollars, to judge volume against (default: the median of "
                         "your last real entries, else what your limit and account allow, else $1,000)")
    sp.add_argument("--save-universe", dest="save_universe", metavar="NAME",
                    help="keep the markets that are in as a list for backtest --universe NAME")
    sp.add_argument("--presets", action="store_true", help="show the presets, the measures and the warnings")
    sp.add_argument("--last", action="store_true", help="show the last screen run here; make no request")
    sp.add_argument("--full", action="store_true", help="also print every measure's words and unit")

    sp = add("insiders", cmd_insiders, "open-market insider purchases for a US stock, in plain words "
                                       "(Insider buying must be on)")
    sp.add_argument("symbol")
    sp.add_argument("--days", type=int, default=90,
                    help="trailing window in days for the dollars-bought and buyer count (default 90)")

    sp = add("positioning", cmd_positioning, "large-speculator positioning for a commodity from the "
                                             "CFTC report (Big traders' positions must be on)")
    sp.add_argument("symbol", help="a commodity OTA knows: GOLD, SILVER, COPPER, OIL/WTI, BRENT, NATGAS")

    sp = add("funds", cmd_funds, "big fund holdings of a US stock from the SEC's quarterly 13F data "
                                 "(reads what is built here; --build downloads, Big fund holdings on)")
    sp.add_argument("symbol", help="a US stock or ETF ticker, e.g. AAPL")
    sp.add_argument("--build", action="store_true",
                    help="download and read the newest data sets (about 75 to 105 MB each, deleted at once)")
    sp.add_argument("--quarters", type=int, default=sec_13f.DEFAULT_QUARTERS,
                    help=f"how many quarters to build (default {sec_13f.DEFAULT_QUARTERS}, at most "
                         f"{sec_13f.MAX_QUARTERS}; more than the default needs --yes after the size is shown)")
    sp.add_argument("--yes", action="store_true", help="go ahead with a download larger than the default")
    sp.add_argument("--map", action="store_true",
                    help="(re)build the CUSIP to ticker map from the SEC fails-to-deliver files")
    sp.add_argument("--cusip", help="the stock's 9-character CUSIP, if you know it; kept and shown as yours")

    sp = add("mood", cmd_mood, "news mood for a market (GDELT, with your exact search words) and the "
                               "crypto market's Fear and Greed number (each source must be on)")
    sp.add_argument("symbol", nargs="?", help="a market, e.g. AAPL; leave out for crypto mood only")
    sp.add_argument("--phrase", help='the exact words to search, e.g. "Apple Inc"; never the bare ticker')
    sp.add_argument("--save", action="store_true", help="keep --phrase as this market's search words")
    sp.add_argument("--forget", action="store_true", help="forget this market's saved search words")
    sp.add_argument("--cached", action="store_true", help="show what is stored; make no request")

    sp = add("rates", cmd_rates, "the latest US Treasury rates known now (US Treasury source must be on)")
    sp.add_argument("--days", type=int, default=5, help="how many recent days to show (default 5)")

    sp = add("stop", cmd_stop, "stop real-money trading; paper keeps running as the control")
    sp.add_argument("name")
    sp.add_argument("--symbol", required=True)
    sp.add_argument("--venue", help="just this venue; otherwise every live venue")

    sp = add("discard", cmd_discard, "stop running a strategy at all -- the only way out")
    sp.add_argument("name")
    sp.add_argument("--symbol")

    sp = add("deployments", cmd_deployments, "what is running: paper, live, or both")

    sp = add("log-check", cmd_log_check, "is the activity log as it was written: unchanged since a date, the "
                                         "entries that do not match, or what cannot be checked")
    sp.epilog = "exit code: 0 unchanged, 1 changed or the check failed, 2 a part could not be checked"
    one = sp.add_mutually_exclusive_group()
    one.add_argument("--code", help="the code from a daily summary message: does the log still fit it")
    one.add_argument("--new-code", dest="new_code", action="store_true",
                     help="make a code now, to keep somewhere that is not on this computer")

    sp = add("wait", cmd_wait, "wait quietly for a signal, a trade, an approval or a problem, then answer once")
    sp.add_argument("--for", dest="kinds", nargs="+", required=True, metavar="KIND",
                    choices=["signal", "opened", "closed", "approval", "problem", "stopped", "any"],
                    help="what to wait for: signal opened closed approval problem stopped any")
    sp.add_argument("--strategy")
    sp.add_argument("--symbol")
    sp.add_argument("--connection")
    sp.add_argument("--timeout", type=float, default=30.0, metavar="MINUTES",
                    help="minutes to wait, default 30, at most 1440; 0 looks once and returns")
    sp.add_argument("--since", metavar="CURSOR",
                    help="the cursor from the last answer: continue exactly after it (default: from now)")

    sp = add("agent", cmd_agent, "show, save or clear the agent name this desk credits actions to")
    sp.add_argument("topic", nargs="?", choices=["models"],
                    help="models: the preferred model per kind of work (a preference your agent reads)")
    sp.add_argument("search", nargs="?",
                    help="with 'models --list', keep only models whose name or id contains this text")
    sp.add_argument("--set", metavar="NAME|kind=model", action="append",
                    help="save the agent label (e.g. grokbot); with 'models', set a kind (e.g. design=model-a)")
    sp.add_argument("--clear", action="store_true",
                    help="remove the saved agent label; with 'models', reset every kind to the default")
    # it takes the search text itself: before Python 3.12 a second positional after an option is refused
    sp.add_argument("--list", dest="list_models", nargs="?", const="", metavar="TEXT",
                    help="with 'models', print the models the picker offers (from a public source), "
                         "or only those whose name or id contains TEXT")
    sp.add_argument("--refresh", action="store_true",
                    help="with 'models --list', renew the saved copy of the model list before printing")

    sp = add("library", cmd_library, "indicators and concepts to build a strategy from (by LuxAlgo)")
    sp.add_argument("--kind", choices=list(library.KINDS), default="indicators")
    sp.add_argument("--q", help="search names, descriptions, aliases and linked concepts")
    sp.add_argument("--family")
    sp.add_argument("--sort", choices=["popular", "newest", "name"], default="popular")
    sp.add_argument("--limit", type=int, default=20)
    sp.add_argument("--slug", help="one item in full, with its article and code")
    sp.add_argument("--families", action="store_true", help="what is in the library, by family")

    sp = add("paper", cmd_paper, "what each forward test has done, and whether it is ready for real money")
    sp.add_argument("name", nargs="?")
    sp.add_argument("--symbol")

    sp = add("stages", cmd_stages, "which of the four steps each strategy is on")
    sp.add_argument("--stage", choices=list(deployments.STAGES))

    sp = add("live-check", cmd_live_check,
             "live vs backtest: did live take the trades the backtest took, at what price and result "
             "(report-only). No strategy: a summary over every pair that has live trades")
    sp.add_argument("name", nargs="?", help="the strategy to check; omit for a summary over all pairs")
    sp.add_argument("--symbol", help="only this market")
    sp.add_argument("--connection", help="only this connection")

    sp = add("after-entry", cmd_after_entry, "where the price went one candle and one day after each entry: a weak entry or a bad exit? "
                                             "Live and paper apart; it measures only")
    sp.add_argument("name", nargs="?", help="only this strategy; omit for all together and each one")
    sp.add_argument("--symbol", help="only this market")
    sp.add_argument("--live", action="store_true", help="only live trades")
    sp.add_argument("--paper", action="store_true", help="only paper trades")
    sp.add_argument("--account", help="for live trades: current (default), all, an account key (a1) or label")
    sp.add_argument("--stored", action="store_true", help="only what is stored already, without reading prices")
    sp = add("late-entry", cmd_late_entry, "a strategy's test again with the entry 5 and 15 minutes or one candle late: how much of the "
                                           "result is left? Never recorded and never counted as a try")
    sp.add_argument("name")
    sp.add_argument("--symbol", required=True)
    sp.add_argument("--max-seconds", dest="max_seconds", type=float, default=late_entry.MAX_SECONDS,
                    help=f"time for the reruns (default {late_entry.MAX_SECONDS:g})")

    add("next", cmd_next, "where you are on the one path and the next thing to do")

    sp = add("rules", cmd_rules, "show the pass rules a backtest must clear, or set them")
    sp.add_argument("--set", action="append", metavar="KEY=VALUE",
                    help="e.g. --set sharpe_min=1.2 --set trades_min=40")
    sp.add_argument("--reevaluate", action="store_true",
                    help="re-decide every strategy's latest run against these rules")

    sp = add("runs", cmd_runs, "the backtests on record for a strategy: what changed, what it did")
    sp.add_argument("name", nargs="?")
    sp.add_argument("--full", action="store_true", help="every field, not just the summary")

    sp = add("share", cmd_share, "turn a backtest run or paper track into a shareable report + issue URL")
    sp.add_argument("name", nargs="?", help="the strategy whose result to share")
    sp.add_argument("--symbol", help="which market's result (defaults to the run's or the first market)")
    sp.add_argument("--run", type=int, help="a specific backtest run number (default: the latest)")
    sp.add_argument("--paper", action="store_true", help="share the paper (forward test) track instead")
    sp.add_argument("--note", help="the trader's own words on why it failed or passed")
    sp.add_argument("--open", action="store_true", help="open the pre-filled issue page (you still press Submit)")
    sp.add_argument("--copy", action="store_true", help="copy the full report to the clipboard")
    sp.add_argument("--out", metavar="PATH", help="write the full report to a file")
    sp.add_argument("--never-ask", dest="never_ask", action="store_true",
                    help="turn off the agent's offer to share results, everywhere")
    sp.add_argument("--decline", action="store_true", help="remember a 'no' for this one result")
    sp.add_argument("--should-offer", dest="should_offer", action="store_true",
                    help="print whether the agent may offer to share this result")

    sp = add("market", cmd_market, "what a symbol is: base, quote, kind, tick size, minimum order")
    sp.add_argument("symbol")
    sp.add_argument("--connection", help="ask this exchange; without it, only the symbol is parsed")
    sp = add("trading", cmd_trading, "trading status: connections (no keys), positions, approvals, journal")
    sp.add_argument("--account", help="only this account's positions and journal: current, all, a key "
                                      "(a2) or a label (see `accounts`)")
    sp = add("accounts", cmd_accounts, "the accounts behind each connection: current, ended, and their "
                                       "results (read-only; starting on a new account is done on the page)")
    sp.add_argument("--show", help="one account, by key (a2) or label, with its closed trades")
    sp.add_argument("--label", help="with --show: give that account a new name (only a local label)")
    sp = add("liquidation", cmd_liquidation, "would the exchange liquidate this entry before its stop? (no venue call)")
    sp.add_argument("--side", required=True, choices=("long", "short"))
    sp.add_argument("--entry", type=float, required=True, help="the price the entry is sized at")
    sp.add_argument("--stop", type=float, required=True, help="the stop-loss price")
    sp.add_argument("--leverage", type=float, help="leverage (default: the --connection's saved leverage)")
    sp.add_argument("--margin-mode", choices=("isolated", "cross"), help="default: the --connection's, else isolated")
    sp.add_argument("--connection", help="take the leverage and margin mode saved for this connection")
    sp.add_argument("--mmr", type=float, help="the venue's maintenance margin rate as a fraction (0.005 = 0.5%%), "
                                              "if you know it; without it the entry is judged on the farthest bound")
    sp.add_argument("--buffer", type=float, help="percent of the stop distance the liquidation must sit past the "
                                                 "stop (default: execution.liquidation_buffer_pct)")
    sp.add_argument("--slippage", type=float, help="percent a fill may move past --entry (default: execution.max_slippage_pct)")
    sp = add("order-delay", cmd_order_delay, "read-only: how long live trades took from signal to order, "
                                             "and what the delay cost")
    sp.add_argument("strategy", nargs="?", help="only this strategy (default: all)")
    sp.add_argument("--symbol", help="only this market, e.g. BTCUSDT")
    sp = add("risk", cmd_risk, "odds of reaching each account's loss floor, at the current risk and smaller (report-only)")
    sp.add_argument("--trades", type=int, default=floor_odds.N_TRADES,
                    help=f"how many trades ahead to simulate (default {floor_odds.N_TRADES})")
    sp.add_argument("--paths", type=int, default=floor_odds.PATHS,
                    help=f"how many Monte Carlo paths (default {floor_odds.PATHS})")

    sp = add("ideas", cmd_ideas, "which kinds of ideas pass, from the runs on record; `ideas next` suggests a "
                                 "kind to test (report only)")
    sp.add_argument("action", nargs="?", choices=("report", "next"), default="report")
    sp.add_argument("--full", action="store_true", help="every strategy, how it was labelled, and the tag map")
    sp.add_argument("--paper", action="store_true", help="also read the paper results of the ones that passed")
    sp.add_argument("--seed", type=int, help="for next: the same seed gives the same suggestion")
    sp.add_argument("--n", type=int, default=1, help="for next: how many kinds to suggest (default 1)")
    sp.add_argument("--exclude", action="append", metavar="FAMILY", choices=ideas.FAMILIES,
                    help="for next: leave this family out")

    sp = add("odds", cmd_odds, "the chance to pass an account's rules, or to be in profit, beside the same "
                               "number with no edge (report only)")
    sp.add_argument("connection", nargs="?", help="which connection; omit for every one")
    sp.add_argument("--strategy", help="use this strategy's latest saved backtest, no connection needed")
    sp.add_argument("--target", type=_positive, help="profit still to make in USD; asks for the chance to pass")
    sp.add_argument("--max-loss", dest="max_loss", type=_positive, help="loss in USD that ends the account")
    sp.add_argument("--daily-loss", dest="daily_loss", type=_positive,
                    help="loss in one day that ends the account, if its rules have one. Your own daily limit is "
                         "read from your limits and only stops that day")
    sp.add_argument("--days", type=_positive, help="calendar days left to the deadline")
    sp.add_argument("--min-days", dest="min_days", type=int, help="trading days needed before a pass counts")
    sp.add_argument("--risk-usd", dest="risk_usd", type=_positive, nargs="+", metavar="USD",
                    help="risk per trade sizes to compare (default: your limit, and 75%% and 50%% of it)")
    sp.add_argument("--trades", type=int, default=floor_odds.N_TRADES,
                    help=f"trades ahead for the profit question (default {floor_odds.N_TRADES})")
    sp.add_argument("--paths", type=int, default=floor_odds.PATHS,
                    help=f"how many futures to play (default {floor_odds.PATHS})")


    sp = add("paper-account", cmd_paper_account,
             "several strategies on one paper account under a rule set (profit target, loss limits, leverage, "
             "fees): replay it over past start dates, or run it forward. Never sends an order")
    sp.add_argument("action", choices=["rules", "replay", "start", "status", "stop"])
    sp.add_argument("id", nargs="?", help="the paper account, for status and stop")
    sp.add_argument("--rules", nargs="+", help="a rule set by name (see `paper-account rules`) or a YAML file "
                                               "(replay takes several)")
    sp.add_argument("--strategies", nargs="+", metavar="NAME:SYMBOL",
                    help="strategy and market, e.g. sample-trend:ZEPHUSDT; add @VERSION to pin one")
    sp.add_argument("--risk-pct", dest="risk_pct", type=_positive, nargs="+", default=[1.0],
                    help="risk per trade, %% of the start balance (replay takes several; default 1)")
    sp.add_argument("--risk-of", dest="risk_of", choices=["start", "balance"], default="start",
                    help="risk per trade as a share of the start balance (default) or of the balance now")
    sp.add_argument("--fee-bps", dest="fee_bps", type=float, nargs="+",
                    help="fee per fill in bps on every market, instead of the rule set's (replay takes several)")
    sp.add_argument("--max-positions", dest="max_positions", type=_count, default=6,
                    help="most positions open at once (default 6)")
    sp.add_argument("--target-r", dest="target_r", type=_positive,
                    help="take-profit in R for signals that give no target (default: none)")
    sp.add_argument("--every", type=_positive, default=7.0, help="replay: days between two start dates (default 7)")
    sp.add_argument("--split", help="replay: also report starts before and after this date, YYYY-MM-DD")
    sp.add_argument("--save", help="replay: save the result under this name, for the page")
    sp.add_argument("--name", help="start: a name for the account instead of a random id")
    sp.add_argument("--offline", action="store_true", help="read only prices already cached")
    sp.add_argument("--no-funding", dest="no_funding", action="store_true", help="replay: leave funding out")
    sp.add_argument("--runs", action="store_true", help="replay: print every run, not only the summary")
    sp.add_argument("--trades", action="store_true", help="status: print every trade and the equity curve")

    sp = add("paper-group", cmd_paper_group,
             "a large forward test: many solo paper accounts under one rule set, with a promotion rule fixed at the "
             "start and a count of how many would pass by luck. Never sends an order")
    sp.add_argument("action", choices=["plan", "start", "refresh", "status", "stop", "list"])
    sp.add_argument("id", nargs="?", help="the group, for refresh, status and stop")
    sp.add_argument("--name", help="plan: the group name; start: another name than the plan's")
    sp.add_argument("--sources", nargs="+", metavar="DIR", help="plan: strategy folders, in order (default: "
                    "the usual strategy folders)")
    sp.add_argument("--runs", help="plan: the saved backtests file (default: runs.jsonl in the data folder)")
    sp.add_argument("--rules", help="plan: a rule set by name (see `paper-account rules`) or a YAML file")
    sp.add_argument("--fee-bps", dest="fee_bps", type=float, help="plan: fee per fill instead of the rule set's")
    sp.add_argument("--risk-pct", dest="risk_pct", type=_positive, default=1.0,
                    help="plan: risk per trade, %% of the start balance (default 1)")
    sp.add_argument("--target-r", dest="target_r", type=_positive,
                    help="plan: take-profit in R for signals that give no target (default: none)")
    sp.add_argument("--markets-per-strategy", dest="markets_per_strategy", type=_count, default=1,
                    help="plan: markets per strategy (default 1; more adds markets of the same asset class)")
    sp.add_argument("--include", nargs="+", metavar="NAME:SYMBOL", help="plan: pairs that are always in")
    sp.add_argument("--tried-extra", dest="tried_extra", type=int, default=0,
                    help="plan: strategies tried elsewhere, counted in the promotion test")
    sp.add_argument("--snapshot", help="plan: a saved market and volume list instead of reading it now")
    sp.add_argument("--pace-days", dest="pace_days", type=int, default=60,
                    help="plan: days of past bars to estimate trades per week (0: skip)")
    sp.add_argument("--out", help="plan: where to write the plan (default: the groups folder)")
    sp.add_argument("--plan", help="start: the plan file")
    sp.add_argument("--past-days", dest="past_days", type=_count,
                    help="start: a check on past data, started this many days ago (labelled so)")
    sp.add_argument("--loop", action="store_true", help="refresh: keep going, after each candle close")
    sp.add_argument("--no-nice", dest="no_nice", action="store_true", help="refresh: keep the normal priority")
    sp.add_argument("--force", action="store_true", help="refresh: play every account again")
    sp.add_argument("--offline", action="store_true", help="read only prices already cached")
    sp.add_argument("--strategy", help="status: one strategy in full, with its trades")
    sp.add_argument("--top", type=_count, default=20, help="status: rows to print")
    sp.add_argument("--sort", default="mean_r", choices=paper_group.SORTS, help="status: sort the rows by this field")

    sp = add("streak", cmd_streak,
             "how long a losing streak is normal for a strategy, and what it costs (report-only)")
    sp.add_argument("name")
    sp.add_argument("--symbol")
    sp.add_argument("--risk", type=float, default=None,
                    help="risk per trade in USD for the cost (default: your max_risk_per_trade_usd limit)")
    add("kill", cmd_kill, "kill switch ON: skip pending approvals, close every position opentradingagents opened "
                          "(trading again is the user's step in the dashboard)")
    sp = add("alerts", cmd_alerts, "away alerts: status, test, a channel on/off, its levels, the daily "
                                   "time. Channels are added on the dashboard page only")
    sp.add_argument("action", nargs="?", default="status",
                    choices=("status", "test", "on", "off", "levels", "daily"))
    sp.add_argument("name", nargs="?", help="the channel's name (for daily: the time, HH:MM local)")
    sp.add_argument("--set", metavar="LEVELS",
                    help="for levels: the ones to keep on, e.g. urgent,decisions (or none)")
    sp = add("market-alert", cmd_market_alert,
             "tell me when: a plain-word price watch that never trades (add, list, remove, check, clear)")
    sp.add_argument("action", nargs="?", default="list",
                    choices=("list", "add", "remove", "check", "clear"))
    sp.add_argument("id", nargs="?", help="the watch id, for remove")
    sp.add_argument("--market", metavar="SYMBOL", help="the market, e.g. SPY or BTC")
    sp.add_argument("--source", help="the public candle source (default phoenix); never Fortell")
    sp.add_argument("--above", type=float, metavar="PRICE", help="tell me at or above this price")
    sp.add_argument("--below", type=float, metavar="PRICE", help="tell me at or below this price")
    sp.add_argument("--up", type=float, metavar="PCT", help="tell me when it moves up this percent")
    sp.add_argument("--down", type=float, metavar="PCT", help="tell me when it moves down this percent")
    sp.add_argument("--window", metavar="DURATION", help="for a move: the time, e.g. 6h or 2d (1 hour to 7 days)")
    sp.add_argument("--repeat", action="store_true", help="tell each time, not once")
    sp.add_argument("--quiet", metavar="DURATION", help="for repeat: the quiet period between, e.g. 2h")
    sp.add_argument("--until", metavar="DATE", help="end date, YYYY-MM-DD, after which it stops on its own")
    sp.add_argument("--confirm", action="store_true", help="add even if the condition is already true now")
    sp = add("stop-entries", cmd_stop_entries,
             "stop opening NEW positions; everything open keeps its stop, target and exits "
             "(allowing them again is the user's step in the dashboard)")
    sp.add_argument("--for", dest="for_", metavar="DURATION",
                    help="allow new trades again by themselves after this long, e.g. 8h, 30m, 1d")

    sp = add("activate", cmd_activate, "the old name for promote --to paper")
    sp.add_argument("name")
    sp.add_argument("--symbol", required=True)
    sp = add("deactivate", cmd_deactivate, "the old name for discard")
    sp.add_argument("name")
    sp.add_argument("--symbol", required=True)
    add("active", cmd_active, "what is being watched, and how each one trades")
    add("scan", cmd_scan, "evaluate every active pair once and print signals")
    sp = add("review", cmd_review, "an honest review of your own trading journal, or set it on a schedule")
    sp.add_argument("--days", type=int, default=None,
                    help="how many days back to look (default 7); also sets the window when scheduling")
    sp.add_argument("--since", help="look back from this date instead, YYYY-MM-DD (UTC)")
    sp.add_argument("--connection", help="only trades on this connection")
    sp.add_argument("--strategy", help="only trades from this strategy")
    sp.add_argument("--account", help="only this account: current, all, a key (a2) or a label")
    sp.add_argument("--text", action="store_true", help="a readable report instead of JSON")
    sp.add_argument("--latest", action="store_true", help="print the latest stored report")
    sp.add_argument("--schedule", nargs="?", const="__show__",
                    choices=["__show__", "off", "daily", "weekly", "days"],
                    help="set the automatic cadence: off | daily | weekly | days (every N days); "
                         "alone, it shows the current schedule. Read-only, so it is allowed here")
    sp.add_argument("--interval-days", dest="interval_days", type=int,
                    help="for --schedule days: run every N days (1 = daily), anchored to the last run")
    sp.add_argument("--weekday", type=int, help="for --schedule weekly: 0 = Monday .. 6 = Sunday")
    sp.add_argument("--at", help="local time of day to run, HH:MM (e.g. 00:00)")
    sp.add_argument("--timezone", help="IANA time zone for --at, e.g. Asia/Kolkata (default UTC)")

    sp = add("lessons", cmd_lessons, "what past work taught: a short list read before the next strategy")
    one = sp.add_mutually_exclusive_group()
    one.add_argument("--add", metavar="TEXT", help="add a lesson (one line)")
    one.add_argument("--edit", nargs=2, metavar=("ID", "TEXT"), help="replace a lesson's text")
    one.add_argument("--remove", metavar="ID", help="remove a lesson by id")
    sp.add_argument("--about", metavar="LABEL",
                    help="a short label for --add/--edit, e.g. commodities, 4h crypto, costs")
    sp.add_argument("--strategy", metavar="NAME",
                    help="attach the numbers from this strategy's latest recorded run")

    sp = add("book", cmd_book, "one read of a market's order book: spread, depth, and what filling your order "
                               "would cost now")
    sp.add_argument("symbol", help="the market, e.g. BTC, ETH or GOLD")
    sp.add_argument("--order-usd", dest="order_usd", type=float, action="append",
                    help="an order size in dollars (repeat for several; default 100)")
    sp.add_argument("--source", help="the price source whose book to read (default: the only one with a book)")
    sp.add_argument("--connection", help="read the book this connection's orders fill against")

    sp = add("book-check", cmd_book_check, "show or change the order book check before each new entry: off "
                                           "(default), watch or block")
    sp.add_argument("--mode", choices=book_check.MODES, help="off, watch (never blocks) or block")
    sp.add_argument("--max-cost-bps", dest="max_cost_bps", type=float, help="most the fill may cost, in bps of the order")
    sp.add_argument("--max-cost-share", dest="max_cost_share", type=float,
                    help="most the fill may cost, as a share of what the trade risks (0.10 = a tenth)")
    sp.add_argument("--max-cost-usd", dest="max_cost_usd", type=float, help="a fixed dollar limit on the fill cost")
    sp.add_argument("--no-cost-usd", dest="no_cost_usd", action="store_true", help="remove the fixed dollar limit")
    sp.add_argument("--spread-multiple", dest="spread_multiple", type=float,
                    help="refuse when the spread is more than this many times its usual width")
    sp.add_argument("--max-spread-bps", dest="max_spread_bps", type=float,
                    help="the spread is never allowed over this, whatever is usual for the market")
    sp.add_argument("--depth-band-bps", dest="depth_band_bps", type=int, choices=book_check.BANDS,
                    help="how far from the middle depth is counted")
    sp.add_argument("--min-depth-multiple", dest="min_depth_multiple", type=float,
                    help="at least this many times the order must rest within the band")
    sp.add_argument("--unreadable", choices=book_check.UNREADABLE, help="what block does when the book cannot be read")
    sp.add_argument("--timeout", type=float, help="seconds the read may take (0.5 to 5)")
    sp.add_argument("--history", action="store_true", help="also list the changes made to it")
    sp.add_argument("--now", action="store_true", help="read the book once and say what the check would do")
    sp.add_argument("--symbol", help="for --now: the market")
    sp.add_argument("--order-usd", dest="order_usd", type=float, action="append", help="for --now: the order in dollars")
    sp.add_argument("--risk-usd", dest="risk_usd", type=float, help="for --now: what the trade risks to its stop")
    sp.add_argument("--side", choices=("long", "short"), default="long", help="for --now: long buys, short sells")
    sp.add_argument("--source", help="for --now: the price source")
    sp.add_argument("--connection", help="for --now: the connection whose book to read")

    sp = add("book-record", cmd_book_record, "the order book recorder for later tests: on, off, markets, status, "
                                             "size (off by default)")
    sp.add_argument("action", choices=("status", "on", "off", "markets", "size"))
    sp.add_argument("names", nargs="*", help="for markets: SOURCE:MARKET names, e.g. phoenix:BTC phoenix:ETH")
    sp.add_argument("--strategies", action="store_true", help="for markets: the markets your strategies run on")
    sp.add_argument("--cap", type=int, help=f"most markets recorded (1 to {book_record.CAP_MAX}, default 50)")
    sp.add_argument("--every", type=int, choices=book_record.EVERY, help="minutes between snapshots (default 60)")
    sp.add_argument("--size-cap-mb", dest="size_cap_mb", type=float, help="stop saving past this many MB (default 200)")
    sp.add_argument("--keep-months", dest="keep_months", type=int, help="months of files kept (default 24)")
    sp.add_argument("--estimate-markets", dest="estimate_markets", type=int, help="for size: estimate for this many markets")

    sp = add("what-if", cmd_what_if, "how the signals you did NOT trade would have ended, and which rule stopped each")
    sp.add_argument("--strategy", help="only this strategy")
    sp.add_argument("--symbol", help="only this market")
    sp.add_argument("--connection", help="only signals meant for this connection")
    sp.add_argument("--account", help="only this account: current, all, a key (a2) or a label")
    sp.add_argument("--since", help="look back from this date, YYYY-MM-DD (UTC)")
    sp.add_argument("--rule", help="only signals this rule stopped, e.g. max_open_positions")
    sp.add_argument("--extra-slots", dest="extra_slots", type=int, default=0,
                    help="show the replay for the max open positions limit plus this many (1-3); "
                         "0 shows 1, 2 and 3")
    sp.add_argument("--refresh", action="store_true",
                    help="fill the price cache now (one market at a time) before reporting")

    cp = sub.add_parser("chat", help="talk to the dashboard chat: wait for the user, reply, status, history, handover")
    csub = cp.add_subparsers(dest="chat_cmd", required=True)

    def cadd(name, fn, help_):
        s = csub.add_parser(name, help=help_)
        s.set_defaults(fn=fn)
        return s

    s = cadd("wait", cmd_chat_wait, "block until the next user message, print it, and exit")
    s.add_argument("--timeout", type=float, default=chat_mod.DEFAULT_TIMEOUT,
                   help=f"seconds to wait before giving up (default {chat_mod.DEFAULT_TIMEOUT:g}); 0 looks once")
    s.add_argument("--session", help="a short label for this session, shown in the dashboard")
    s.add_argument("--agent", help="the agent name (defaults to the desk's attribution)")
    s = cadd("reply", cmd_chat_reply, "send the agent's reply to the dashboard (text, or on stdin)")
    s.add_argument("text", nargs="?", help="the reply text; omit to read it from stdin. The panel "
                   "shows a small markdown set: blank lines between paragraphs, headings, bold, italic, "
                   "bulleted and numbered lists (one level of nesting), tables with number columns, "
                   "inline code and code blocks, quotes, dividers, https links and in-page "
                   "[Open Positions](#positions) links. Write short, structured answers: the answer "
                   "first, then a list or a small table. A signed money or percent figure in a bold run "
                   "or a table cell shows green for a gain and red for a loss on its own.")
    s.add_argument("--to", help="the id of the user message this answers (from `chat wait`)")
    s.add_argument("--session", help="a short label for this session")
    s.add_argument("--agent", help="the agent name (defaults to the desk's attribution)")
    s = cadd("status", cmd_chat_status, "post a short progress line while you work")
    s.add_argument("text", help="the progress line")
    s.add_argument("--session", help="a short label for this session")
    s = cadd("history", cmd_chat_history, "the recent dashboard chat (read-only)")
    s.add_argument("--last", type=int, default=20, help="how many messages (default 20)")
    s = cadd("handover", cmd_chat_handover, "a short brief for a brand-new session (goal, strategies, recent chat)")
    s.add_argument("--last", type=int, default=12, help="how many recent chat messages to include")
    s = cadd("do", cmd_chat_do, "ask the dashboard to run a money action from the fixed list (run, ask, or refuse)")
    s.add_argument("kind", nargs="?", help="the action: " + ", ".join(chat_mod.chat_actions.KINDS))
    s.add_argument("--for", dest="for_id", help="the id of the user message this acts on (required to ask)")
    s.add_argument("--status", help="instead of acting, report the outcome of a proposal by id")
    # each field is collected as a list, so one given twice is refused rather than silently replaced
    s.add_argument("--strategy", action="append", help="the strategy name")
    s.add_argument("--symbol", action="append", help="the market symbol, e.g. BTCUSDT")
    s.add_argument("--connection", action="append", help="the connection (account) the action is on")
    s.add_argument("--account", action="append", help="the same as --connection; must agree with it")
    s.add_argument("--venue", action="append", help="the same as --connection; must agree with it")
    s.add_argument("--limit", action="append", help="a limit to change, KEY=VALUE (repeatable, each key once)")
    # never accepted from the agent: kept only so a call that tries is refused with a plain reason
    s.add_argument("--approval", action="append", help=argparse.SUPPRESS)
    s.add_argument("--anyway", action="store_true", help=argparse.SUPPRESS)

    sp = add("dashboard", cmd_dashboard, "open the live dashboard (active strategies, signals, history)")
    sp.add_argument("--port", type=int, default=8765)
    sp.add_argument("--host", default="127.0.0.1")
    sp.add_argument("--open", action="store_true", help="open the browser")
    sp.add_argument("--remote", action="store_true",
                    help="also serve a remote link behind a rotating access code (off by default)")
    sp.add_argument("--remote-port", dest="remote_port", type=int,
                    help="the remote listener's loopback port (default 8766); a tunnel points here")
    sp.add_argument("--public-host", dest="public_host",
                    help="the host name of your own HTTPS tunnel or private network; no cloudflared is started")
    sp.add_argument("--cloudflared", metavar="PATH",
                    help="the cloudflared to run, when it is not on PATH or in a usual install folder")
    sp.add_argument("--no-tunnel", dest="no_tunnel", action="store_true",
                    help="do not start cloudflared even when it is installed")

    add("access-code", cmd_access_code, "the current access code for the remote link, and when it changes")
    sp = add("remote", cmd_remote, "what the remote link may do, or lower it (raising is done on the dashboard page)")
    sp.add_argument("--access", choices=["read", "view", "full"],
                    help="lower only. read: see everything, change nothing | view: also press Stop all trading | full: everything but keys")
    sp.add_argument("--keys", choices=["on", "off"], help="off: no exchange keys over the link (on is set on the dashboard page)")
    sp.add_argument("--end-sessions", dest="end_sessions", action="store_true",
                    help="sign out every browser signed in over the remote link")
    return p


def main(argv: Optional[List[str]] = None) -> None:
    args = build_parser().parse_args(argv)
    args.argv = list(sys.argv[1:] if argv is None else argv)   # what was typed, for ``backtest --plan``
    try:
        args.fn(args)
        if kept.status():
            sys.exit(1)
    except (spec.SpecError, ValueError, RuntimeError, OSError) as e:
        _print(certs.fields(e))
        sys.exit(2)


if __name__ == "__main__":
    main()
