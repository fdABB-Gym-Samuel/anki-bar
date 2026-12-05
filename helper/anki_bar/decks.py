"""Decks given by a link or a local file: imported once, then synced like any deck.

A link is downloaded once into <data dir>/decks/; a file is imported from where it is.
"""

import json
import os
import urllib.request
from pathlib import PurePosixPath
from urllib.parse import urlparse

from anki.collection import Collection, ImportAnkiPackageRequest
from anki.import_export_pb2 import ImportAnkiPackageOptions

from . import paths
from .session import Session


def _dir():
    d = paths.data_dir() / "decks"
    d.mkdir(mode=0o700, exist_ok=True)
    return d


def _imported() -> list[str]:
    try:
        data = json.loads((_dir() / "imported.json").read_text())
        return [u for u in data if isinstance(u, str)] if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _record(url: str) -> None:
    urls = _imported() + [url]
    tmp = _dir() / "imported.json.tmp"
    tmp.write_text(json.dumps(urls))
    os.replace(tmp, _dir() / "imported.json")


USER_AGENT = "anki-bar/0.1 (Anki deck download)"   # some hosts refuse Python-urllib


def _fetch(source: str):
    """A local .apkg path as is; a url downloaded once into <data dir>/decks/."""
    if source.startswith("/"):
        if not os.path.isfile(source):
            raise FileNotFoundError(f"no such file: {source}")
        return source
    return _download(source)


def _download(url: str):
    name = PurePosixPath(urlparse(url).path).name or "deck.apkg"
    target = _dir() / name
    if target.is_file() and target.stat().st_size > 0:
        return target
    tmp = target.with_name(target.name + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as resp, open(tmp, "wb") as f:
        while chunk := resp.read(1 << 16):
            f.write(chunk)
    os.replace(tmp, target)
    return target


def ensure(col: Collection, session: Session) -> dict:
    """Download and import configured link decks that are missing and never imported.

    Returns {"imported": [deck names], "errors": [messages]}.
    """
    imported, errors = [], []
    done = _imported()
    for name, url in session.settings.deck_sources.items():
        if col.decks.id_for_name(name) is not None or url in done:
            continue
        try:
            path = _fetch(url)
        except Exception as e:  # noqa: BLE001 - reported, retried at the next sync
            errors.append(f"could not get {name} from {url}: {e}")
            continue
        try:
            col.import_anki_package(ImportAnkiPackageRequest(
                package_path=str(path), options=ImportAnkiPackageOptions(with_scheduling=False)))
        except Exception as e:  # noqa: BLE001
            errors.append(f"could not import {name} from {path}: {e}")
            continue
        if col.decks.id_for_name(name) is None:
            errors.append(f"the file from {url} has no deck called {name!r}; check the name")
            continue
        _record(url)
        imported.append(name)
    if imported:
        session.refresh()  # re-check mappings, apply newPerDay to the new deck
    return {"imported": imported, "errors": errors}
