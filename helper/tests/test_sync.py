import json
import os
import subprocess
import sys

import pytest
from conftest import DECK, import_deck

from anki_bar import auth, paths, settings, sync
from anki_bar.session import Session


def session(col, raw=None):
    s = Session(col)
    s.configure(*settings.parse(raw or {"decks": [DECK]}))
    return s


def test_login_writes_auth_only_key(data_dir, sync_server):
    auth.login("u", "p", sync_server)
    path = paths.auth_path()
    assert (os.stat(path).st_mode & 0o777) == 0o600
    data = json.loads(path.read_text())
    assert data["hkey"]
    assert "p" not in data.values() and "password" not in data


def test_login_bad_password(data_dir, sync_server):
    with pytest.raises(Exception):
        auth.login("u", "wrong", sync_server)
    assert not paths.auth_path().exists()


@pytest.mark.parametrize("content", ["{", "", None])
def test_corrupt_auth_is_logged_out(deck_col, content):
    if content is not None:
        paths.auth_path().write_text(content)
    assert sync.sync(deck_col, session(deck_col))["status"] == "loggedOut"


def test_auth_mode_fixed_on_load(data_dir, sync_server):
    auth.login("u", "p", sync_server)
    os.chmod(paths.auth_path(), 0o644)
    assert auth.load() is not None
    assert (os.stat(paths.auth_path()).st_mode & 0o777) == 0o600


def _uploaded(device, sync_server):
    """Device A holds the deck and has uploaded it to the server."""
    a = device("a")
    import_deck(a)
    auth.login("u", "p", sync_server)
    s = session(a)
    first = sync.sync(a, s)
    assert (first["status"], first["fullSync"]) == ("fullSyncRequired", "upload")
    assert sync.resolve_full(a, s, "upload")["status"] == "ready"
    return a, s


def test_first_sync_uploads_requires_choice(device, sync_server):
    a, s = _uploaded(device, sync_server)
    assert sync.sync(a, s)["status"] == "ready"


def test_empty_local_downloads_automatically(device, sync_server):
    _uploaded(device, sync_server)
    b = device("b")
    auth.login("u", "p", sync_server)
    s = session(b, {"decks": [DECK], "newPerDay": 5})
    assert sync.sync(b, s)["status"] == "ready"
    assert len(b.find_notes("")) == 300
    conf = b.decks.config_dict_for_deck_id(b.decks.id_for_name(DECK))
    assert conf["name"] == f"anki-bar: {DECK}" and conf["new"]["perDay"] == 5


def test_two_way_reviews(device, sync_server):
    a, sa = _uploaded(device, sync_server)
    b = device("b")
    auth.login("u", "p", sync_server)
    sb = session(b)
    sync.sync(b, sb)
    device("a")
    card_id = sa.state()["card"]["id"]
    sa.answer(card_id, 3)
    assert sync.sync(a, sa)["status"] == "ready"
    device("b")
    assert sync.sync(b, sb)["status"] == "ready"
    assert b.get_card(card_id).reps == 1


def test_conflict_waits_for_choice(device, sync_server):
    a, sa = _uploaded(device, sync_server)
    b = device("b")
    auth.login("u", "p", sync_server)
    sb = session(b)
    sync.sync(b, sb)
    basic = b.models.by_name("Basic")
    b.models.add_field(basic, b.models.new_field("Extra"))
    b.models.update_dict(basic)
    r = sync.sync(b, sb)
    assert r["status"] == "fullSyncRequired"
    assert sync.resolve_full(b, sb, "upload")["status"] == "ready"
    device("a")
    sa.answer(sa.state()["card"]["id"], 3)
    r = sync.sync(a, sa)
    assert (r["status"], r["fullSync"]) == ("fullSyncRequired", "both")
    assert sa.state()["unsyncedReviews"] == 1
    assert sync.resolve_full(a, sa, "download")["status"] == "ready"
    assert sa.state()["unsyncedReviews"] == 0


def test_server_down_is_offline(deck_col):
    from anki.collection import SyncAuth
    import socket
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    auth.save(SyncAuth(hkey="k", endpoint=f"http://127.0.0.1:{port}/"))
    r = sync.sync(deck_col, session(deck_col))
    assert r["status"] == "offline" and r["message"]


def test_wrong_key_is_logged_out(deck_col, sync_server):
    from anki.collection import SyncAuth
    auth.save(SyncAuth(hkey="bogus", endpoint=sync_server))
    r = sync.sync(deck_col, session(deck_col))
    assert r["status"] == "loggedOut" and "anki-bar login" in r["message"]


def test_cli_login(data_dir, sync_server):
    env = dict(os.environ)
    r = subprocess.run([sys.executable, "-m", "anki_bar", "login", "--endpoint", sync_server],
                       input="u\np\n", text=True, capture_output=True, env=env, timeout=60)
    assert r.returncode == 0, r.stderr
    assert paths.auth_path().exists()
    assert "Logged in" in r.stdout


def test_resolve_rechecks_before_overwriting(device, sync_server):
    a = device("a")
    import_deck(a)
    auth.login("u", "p", sync_server)
    sa = session(a)
    assert sync.sync(a, sa)["fullSync"] == "upload"   # server empty, user hasn't chosen yet
    b = device("b")
    import_deck(b)
    auth.login("u", "p", sync_server)
    sb = session(b)
    sync.sync(b, sb)
    assert sync.resolve_full(b, sb, "upload")["status"] == "ready"   # the phone uploads first
    device("a")
    r = sync.resolve_full(a, sa, "upload")   # stale choice made when AnkiWeb was empty
    assert (r["status"], r["fullSync"]) == ("fullSyncRequired", "both")
