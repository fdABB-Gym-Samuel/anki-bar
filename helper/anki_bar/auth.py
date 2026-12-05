"""The AnkiWeb sync key (never the password), in auth.json (mode 0600)."""

import json
import os
import sys

from anki.collection import SyncAuth

from . import paths


def _log(msg: str) -> None:
    print(f"anki-bar: {msg}", file=sys.stderr)


def load() -> SyncAuth | None:
    path = paths.auth_path()
    try:
        data = json.loads(path.read_text())
        hkey = data["hkey"]
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as e:
        _log(f"ignoring unreadable {path}: {e}")
        return None
    if not isinstance(hkey, str) or not hkey:
        _log(f"ignoring {path}: no key")
        return None
    if (os.stat(path).st_mode & 0o777) != 0o600:
        os.chmod(path, 0o600)
    endpoint = data.get("endpoint")
    return SyncAuth(hkey=hkey, endpoint=endpoint) if endpoint else SyncAuth(hkey=hkey)


def save(auth: SyncAuth) -> None:
    path = paths.auth_path()
    tmp = path.with_suffix(".tmp")
    data = {"hkey": auth.hkey}
    if auth.endpoint:
        data["endpoint"] = auth.endpoint
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def mtime() -> float | None:
    try:
        return os.stat(paths.auth_path()).st_mtime
    except FileNotFoundError:
        return None


def login(username: str, password: str, endpoint: str | None) -> SyncAuth:
    """Log in to AnkiWeb (or `endpoint`) without opening a collection; save the key."""
    from anki._backend import RustBackend
    from anki.sync_pb2 import SyncLoginRequest

    backend = RustBackend()
    auth = backend.sync_login(SyncLoginRequest(username=username, password=password, endpoint=endpoint))
    if endpoint and not auth.endpoint:
        auth = SyncAuth(hkey=auth.hkey, endpoint=endpoint)
    save(auth)
    return auth
