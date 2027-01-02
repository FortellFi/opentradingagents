"""Exchange API keys: kept on this computer, never in the repo and never given to the agent.

macOS: the login Keychain (``security`` command, service "opentradingagents"), apart for each data
folder (``_account``).
Elsewhere: ``~/.opentradingagents/secrets/<name>.json``, not encrypted. On Linux only the owner can
open it (0600). On Windows that mode does nothing, so the file is as private as the user folder it
is in. The dashboard names the place it uses (``backend``).

No key ever goes into an exception message, a log, the journal or a dashboard reply. On macOS
the key is never a command-line argument either: other programs on the Mac can read those.
``security -i`` reads its command from stdin instead (see ``man security``), and the key
goes in as hexadecimal (``-X``), so it needs no quoting.
"""
import hashlib
import json
import os
import platform
import subprocess
from pathlib import Path
from typing import Dict, Iterable, Optional

from . import state

SERVICE = "opentradingagents"
# ``security -i`` reads one command line of at most about 4095 characters; a longer one is
# cut and the rest run as a second command. Stay well below that.
_MAX_LINE = 4000


class SecretStoreError(RuntimeError):
    """A fixed message that never contains the key."""


def name_ok(name: str) -> bool:
    """The characters a connection name may have (``Trader.add_connection`` uses the same rule).
    The name becomes a file name on Linux and Windows, so nothing else is ever let through."""
    return bool(name) and all(c.isalnum() or c in "-_ " for c in name)


def _check_name(name: str) -> None:
    if not isinstance(name, str) or not name_ok(name):
        raise SecretStoreError("that connection name cannot be used for keys: use letters, numbers, "
                               "spaces, - or _")


def _account(name: str) -> str:
    """The name a key has in the macOS Keychain. The Keychain is one for the whole computer, so a
    second data folder (``OPENTRADINGAGENTS_HOME``: a test, a preview, a copy) must never open the keys
    of the first by using the same connection name, or its kill switch and loss floor would act on
    the first one's account. Only the usual folder uses the plain name; every other folder has its own
    keys, marked with that folder."""
    home = state.home().resolve()
    if home == (Path.home() / ".opentradingagents").resolve():
        return name
    return f"{name}@{hashlib.sha256(str(home).encode('utf-8')).hexdigest()[:16]}"   # @: in no connection name


def backend() -> str:
    system = platform.system()
    if system == "Darwin":
        return "macOS Keychain"
    if system == "Windows":   # the owner-only mode below does nothing there, so it is not claimed
        return "an unencrypted file in your user folder (~/.opentradingagents/secrets)"
    return "an unencrypted file only your user can open (~/.opentradingagents/secrets)"


#: Goes up whenever this process stores or removes a key, so a copy kept to hide key values in
#: text (see ``remote.py``) is read again at once.
changes = 0


def _changed() -> None:
    global changes
    changes += 1


def save(name: str, secret: Dict[str, str]) -> None:
    _check_name(name)
    _changed()
    blob = json.dumps(secret)
    if platform.system() == "Darwin":
        if any(c in name for c in '"\\\n\r'):
            raise SecretStoreError("the connection name cannot contain quotes, backslashes or line breaks")
        line = (f'add-generic-password -U -s "{SERVICE}" -a "{_account(name)}" '
                f'-X {blob.encode("utf-8").hex()}\n')
        if len(line) > _MAX_LINE:
            raise SecretStoreError("these keys are too long for the macOS Keychain. Nothing was saved")
        try:
            r = subprocess.run(["security", "-i"], input=line, capture_output=True, text=True)
        except OSError:
            raise SecretStoreError("could not run the macOS Keychain tool. Nothing was saved") from None
        if r.returncode != 0:
            # stdout and stderr are left out on purpose: never echo anything near the key
            raise SecretStoreError(f"the macOS Keychain did not save the keys (code {r.returncode}). "
                                   "Nothing was saved")
        return
    d = state.home() / "secrets"
    d.mkdir(mode=0o700, exist_ok=True)
    p = d / f"{name}.json"
    fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(blob)


def _parse(text: str) -> Dict[str, str]:
    """The stored JSON. ``find-generic-password -w`` may print stored data as hexadecimal,
    so that form is read too. A parse error never carries the text it failed on."""
    text = text.strip()
    try:
        return json.loads(text)
    except ValueError:
        pass
    try:
        return json.loads(bytes.fromhex(text).decode("utf-8"))
    except ValueError:
        raise SecretStoreError("the stored keys for this connection are damaged; connect it again") from None


def load(name: str) -> Optional[Dict[str, str]]:
    _check_name(name)
    if platform.system() == "Darwin":
        r = subprocess.run(["security", "find-generic-password", "-s", SERVICE, "-a", _account(name), "-w"],
                           capture_output=True, text=True)
        out = _parse(r.stdout) if r.returncode == 0 and r.stdout.strip() else None
    else:
        p = state.home() / "secrets" / f"{name}.json"
        out = _parse(p.read_text()) if p.exists() else None
    _remember(out)
    return out


def _remember(secret: Optional[Dict]) -> None:
    """Keys this process now holds are hidden from any text it shows or stores (in memory only)."""
    if isinstance(secret, dict):
        from .secret_scan import remember_exact
        remember_exact([v for v in secret.values() if isinstance(v, str)])


def delete(name: str) -> None:
    _check_name(name)
    _changed()
    if platform.system() == "Darwin":
        subprocess.run(["security", "delete-generic-password", "-s", SERVICE, "-a", _account(name)], capture_output=True)
        return
    p = state.home() / "secrets" / f"{name}.json"
    if p.exists():
        p.unlink()


def redact(text: str, secret_values: Iterable[str]) -> str:
    """``text`` with every key value in it replaced, for error text that came from a venue."""
    for v in sorted((str(v) for v in secret_values if v), key=len, reverse=True):
        if len(v) >= 6:
            text = text.replace(v, "[hidden]")
    return text
