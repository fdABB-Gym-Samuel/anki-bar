import functools
import http.server
import json
import os
import shutil
import threading

import pytest
from conftest import DECK

from anki_bar import decks, paths, settings
from anki_bar.session import Session


@pytest.fixture
def deck_server(tmp_path):
    """Serves the test deck over http://127.0.0.1; counts requests."""
    root = tmp_path / "www"
    root.mkdir()
    shutil.copy(os.environ["ANKI_BAR_TEST_DECK"], root / "hsk1.apkg")
    hits = []
    agents = []

    class Handler(http.server.SimpleHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            agents.append(self.headers.get("User-Agent", ""))
            if self.headers.get("User-Agent", "").startswith("Python-urllib"):
                self.send_error(403)  # like audio.hskstory.com
                return
            super().do_GET()

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(root)))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", hits
    srv.shutdown()


def configured(col, entries):
    s = Session(col)
    s.configure(*settings.parse({"decks": entries}))
    return s


def test_parse_deck_entries():
    s, errors = settings.parse({"decks": ["A", {"name": "B", "url": "https://x/b.apkg"}]})
    assert errors == []
    assert s.decks == ["A", "B"]
    assert s.deck_sources == {"B": "https://x/b.apkg"}


def test_parse_rejects_bad_entries():
    s, errors = settings.parse({"decks": ["A", {"name": "B"}, {"name": "C", "url": "http://evil/c.apkg"}, 5]})
    assert s.decks == ["A", "B", "C"]
    assert s.deck_sources == {}
    assert len(errors) == 3


def test_downloads_and_imports_missing_deck(data_dir, deck_server):
    from anki.collection import Collection
    base, hits = deck_server
    col = Collection(str(paths.collection_path()))
    try:
        s = configured(col, [{"name": DECK, "url": f"{base}/hsk1.apkg"}])
        result = decks.ensure(col, s)
        assert result == {"imported": [DECK], "errors": []}
        assert len(col.find_notes("")) == 300
        assert (paths.data_dir() / "decks" / "hsk1.apkg").is_file()
        assert json.loads((paths.data_dir() / "decks" / "imported.json").read_text()) == [f"{base}/hsk1.apkg"]
        assert decks.ensure(col, s) == {"imported": [], "errors": []}
        assert len(hits) == 1
    finally:
        col.close()


def test_never_reimports_after_deletion(data_dir, deck_server):
    from anki.collection import Collection
    base, hits = deck_server
    col = Collection(str(paths.collection_path()))
    try:
        s = configured(col, [{"name": DECK, "url": f"{base}/hsk1.apkg"}])
        decks.ensure(col, s)
        col.decks.remove([col.decks.id_for_name(DECK)])
        assert decks.ensure(col, s)["imported"] == []
        assert len(hits) == 1
    finally:
        col.close()


def test_existing_deck_is_not_downloaded(deck_col, deck_server):
    base, hits = deck_server
    s = configured(deck_col, [{"name": DECK, "url": f"{base}/hsk1.apkg"}])
    assert decks.ensure(deck_col, s) == {"imported": [], "errors": []}
    assert hits == []


def test_download_failure_is_reported(data_dir, deck_server):
    from anki.collection import Collection
    base, _ = deck_server
    col = Collection(str(paths.collection_path()))
    try:
        s = configured(col, [{"name": DECK, "url": f"{base}/missing.apkg"}])
        r = decks.ensure(col, s)
        assert r["imported"] == [] and len(r["errors"]) == 1 and DECK in r["errors"][0]
        assert not (paths.data_dir() / "decks" / "imported.json").exists()
    finally:
        col.close()


def test_wrong_deck_name_is_reported(data_dir, deck_server):
    from anki.collection import Collection
    base, _ = deck_server
    col = Collection(str(paths.collection_path()))
    try:
        s = configured(col, [{"name": "Wrong Name", "url": f"{base}/hsk1.apkg"}])
        r = decks.ensure(col, s)
        assert r["imported"] == [] and "Wrong Name" in r["errors"][0]
    finally:
        col.close()


def test_parse_file_entries(tmp_path):
    f = tmp_path / "d.apkg"
    f.write_bytes(b"x")
    s, errors = settings.parse({"decks": [{"name": "B", "file": str(f)}, {"name": "C", "file": "/nope.apkg"},
                                          {"name": "D", "file": "relative.apkg"}]})
    assert s.decks == ["B", "C", "D"]
    assert s.deck_sources == {"B": str(f), "C": "/nope.apkg"}
    assert len(errors) == 1 and "D" in errors[0]


def test_imports_local_file(data_dir):
    from anki.collection import Collection
    col = Collection(str(paths.collection_path()))
    try:
        s = configured(col, [{"name": DECK, "file": os.environ["ANKI_BAR_TEST_DECK"]}])
        assert decks.ensure(col, s) == {"imported": [DECK], "errors": []}
        assert len(col.find_notes("")) == 300
        assert decks.ensure(col, s)["imported"] == []
    finally:
        col.close()


def test_missing_local_file_is_reported(data_dir):
    from anki.collection import Collection
    col = Collection(str(paths.collection_path()))
    try:
        s = configured(col, [{"name": DECK, "file": "/nope/deck.apkg"}])
        r = decks.ensure(col, s)
        assert r["imported"] == [] and "/nope/deck.apkg" in r["errors"][0]
    finally:
        col.close()
