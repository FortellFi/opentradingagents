"""Strategy spec: loading, validation and the signal contract.

A strategy is a folder::

    strategies/<name>/
        strategy.md     # YAML frontmatter (name, timeframe, markets, ...) then the idea in words
        signal.py       # def generate(candles, params, position) -> dict
        SKILL.md        # optional review guide for the AI filter
        backtest.json   # written by `opentradingagents backtest --write` / CI

``generate`` receives only CLOSED candles (oldest first). Each candle is a dict with
``ts`` (ms epoch, bar open time), ``open``, ``high``, ``low``, ``close``, ``volume``.
``position`` is ``"long"``, ``"short"`` or ``"flat"``. It must return::

    {"action": "long" | "short" | "flat" | "hold",
     "stop": float | None, "target": float | None, "reason": str}

``long``/``short`` = be in that position (enter or flip). ``flat`` = exit / stay out.
``hold`` = change nothing. A new entry must carry a ``stop`` (it is used for sizing).
"""
import importlib.util
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

try:
    import yaml
except ImportError:  # zero-dependency fallback
    from . import miniyaml as yaml  # type: ignore

ACTIONS = ("long", "short", "flat", "hold")
MODES = ("algo",)
TIMEFRAME_RE = re.compile(r"^\d+[mhdw]$")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")

DEFAULT_RISK = {
    "risk_per_trade_pct": 1.0,  # % of equity lost if the stop is hit
    "max_leverage": 1.0,  # notional cap as a multiple of equity
    "allow_short": True,
}


class SpecError(ValueError):
    pass


@dataclass
class Strategy:
    name: str
    path: Path
    version: str
    description: str
    author: str
    license: str
    mode: str
    markets: List[str]
    timeframe: str
    lookback: int
    data: Optional[str]
    params: Dict[str, Any]
    risk: Dict[str, Any]
    tags: List[str] = field(default_factory=list)
    source_url: Optional[str] = None
    _generate: Optional[Callable] = field(default=None, repr=False)

    @property
    def built(self) -> bool:
        """An idea becomes runnable when its signal.py exists. Until then it is a
        description waiting to be written, not a broken strategy."""
        return (self.path / "signal.py").exists()

    @property
    def skill_path(self) -> Optional[Path]:
        p = self.path / "SKILL.md"
        return p if p.exists() else None

    def generate(self, candles: List[dict], position: str = "flat", params: Optional[dict] = None) -> dict:
        if not self.built:
            raise SpecError(f"{self.name} is an idea with no signal.py yet. "
                            f"Ask Claude to write it: it has {self.path / 'strategy.md'} to work from.")
        if self._generate is None:
            self._generate = _load_generate(self.path / "signal.py", self.name)
        merged = dict(self.params)
        if params:
            merged.update(params)
        sig = self._generate(candles, merged, position)
        return normalize_signal(sig)


def normalize_signal(sig: Any) -> dict:
    if not isinstance(sig, dict):
        raise SpecError(f"generate() must return a dict, got {type(sig).__name__}")
    action = str(sig.get("action", "")).lower()
    if action not in ACTIONS:
        raise SpecError(f"signal action must be one of {ACTIONS}, got {sig.get('action')!r}")
    return {
        "action": action,
        "stop": _opt_float(sig.get("stop")),
        "target": _opt_float(sig.get("target")),
        "reason": str(sig.get("reason", "")),
    }


def _opt_float(v: Any) -> Optional[float]:
    return None if v is None else float(v)


def _load_generate(path: Path, name: str) -> Callable:
    if not path.exists():
        raise SpecError(f"{name}: missing signal.py")
    mod_name = "opentradingagents_signal_" + name.replace("-", "_")
    spec = importlib.util.spec_from_file_location(mod_name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    fn = getattr(module, "generate", None)
    if not callable(fn):
        raise SpecError(f"{name}: signal.py must define generate(candles, params, position)")
    return fn


def read_front_matter(path: Path) -> tuple:
    """Split ``strategy.md`` into its YAML frontmatter and the prose below it."""
    text = path.read_text()
    if not text.startswith("---"):
        raise SpecError(f"{path.parent.name}: strategy.md must start with a --- frontmatter block")
    parts = text.split("---", 2)
    if len(parts) < 3:
        raise SpecError(f"{path.parent.name}: strategy.md frontmatter is not closed with ---")
    return parts[1], parts[2].strip()


def _first_paragraph(body: str) -> str:
    """The description, when the frontmatter does not give one: the first real paragraph."""
    for block in body.split("\n\n"):
        block = block.strip()
        if block and not block.startswith("#"):
            return " ".join(block.split())
    return ""


def load_strategy(folder: Path) -> Strategy:
    folder = Path(folder)
    meta_path = folder / "strategy.md"
    if not meta_path.exists():
        raise SpecError(f"{folder}: missing strategy.md")
    front, body = read_front_matter(meta_path)
    try:
        meta = yaml.safe_load(front) or {}
    except yaml.YAMLError as e:
        raise SpecError(f"{folder.name}: invalid frontmatter: {e}") from e
    meta.setdefault("description", _first_paragraph(body))
    errors = validate_meta(meta, folder)
    if errors:
        raise SpecError(f"{folder.name}: " + "; ".join(errors))
    risk = dict(DEFAULT_RISK)
    risk.update(meta.get("risk") or {})
    return Strategy(
        name=meta["name"],
        path=folder,
        version=str(meta.get("version", "0.1.0")),
        description=meta.get("description", ""),
        author=meta.get("author", "unknown"),
        license=meta.get("license", "Apache-2.0"),
        mode=meta.get("mode", "algo"),
        markets=list(meta["markets"]),
        timeframe=meta["timeframe"],
        lookback=int(meta.get("lookback", 300)),
        data=meta.get("data"),
        params=dict(meta.get("params") or {}),
        risk=risk,
        tags=list(meta.get("tags") or []),
        source_url=meta.get("source_url"),
    )


def validate_meta(meta: dict, folder: Path) -> List[str]:
    errors = []
    name = meta.get("name")
    if not name or not NAME_RE.match(str(name)):
        errors.append("name must be lowercase letters, digits and dashes")
    elif name != folder.name:
        errors.append(f"name {name!r} must match folder name {folder.name!r}")
    if meta.get("mode", "algo") not in MODES:
        errors.append(f"mode must be one of {MODES}")
    markets = meta.get("markets")
    if not isinstance(markets, list) or not markets:
        errors.append("markets must be a non-empty list")
    if not TIMEFRAME_RE.match(str(meta.get("timeframe", ""))):
        errors.append("timeframe must look like 15m, 1h, 4h or 1d")
    if meta.get("data") is not None and not isinstance(meta["data"], str):
        errors.append("data must be a source name, e.g. binance or fortell")
    lookback = meta.get("lookback", 300)
    if not isinstance(lookback, int) or lookback < 10:
        errors.append("lookback must be an integer >= 10")
    risk = meta.get("risk") or {}
    if not isinstance(risk, dict):
        errors.append("risk must be a mapping")
    else:
        unknown = set(risk) - set(DEFAULT_RISK)
        if unknown:
            errors.append(f"unknown risk keys: {sorted(unknown)}")
        rpt = risk.get("risk_per_trade_pct", 1.0)
        if not isinstance(rpt, (int, float)) or not 0 < rpt <= 5:
            errors.append("risk.risk_per_trade_pct must be in (0, 5]")
    return errors


def strategies_dirs() -> List[Path]:
    dirs = []
    env = os.environ.get("OPENTRADINGAGENTS_PATH")
    if env:
        dirs.extend(Path(p) for p in env.split(os.pathsep) if p)
    repo_default = Path(__file__).resolve().parents[1] / "strategies"
    if repo_default.exists():
        dirs.append(repo_default)
    local = Path.cwd() / "strategies"
    if local.exists() and local.resolve() not in [d.resolve() for d in dirs]:
        dirs.append(local)
    return dirs


def discover() -> Dict[str, Path]:
    found: Dict[str, Path] = {}
    for d in strategies_dirs():
        for child in sorted(d.iterdir()):
            if (child / "strategy.md").exists() and child.name not in found:
                found[child.name] = child
    return found


def get(name: str) -> Strategy:
    found = discover()
    if name not in found:
        raise SpecError(f"unknown strategy {name!r}. Known: {', '.join(found) or 'none'}")
    return load_strategy(found[name])
