"""Where the helper keeps its collection, AnkiWeb key and UI state."""

import os
from pathlib import Path


def data_dir() -> Path:
    """$ANKI_BAR_DATA, else $XDG_DATA_HOME/anki-bar, else ~/.local/share/anki-bar.

    Created (mode 0700) if missing.
    """
    override = os.environ.get("ANKI_BAR_DATA")
    if override:
        d = Path(override)
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
        d = Path(base) / "anki-bar"
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    return d


def collection_path() -> Path:
    return data_dir() / "collection.anki2"


def auth_path() -> Path:
    return data_dir() / "auth.json"


def state_path() -> Path:
    return data_dir() / "state.json"
