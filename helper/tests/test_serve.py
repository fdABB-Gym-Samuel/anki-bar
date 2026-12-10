import io
import json
import os
import select
import subprocess
import sys
import threading
import time

from conftest import DECK

from anki_bar import paths, sync
from anki_bar.serve import Server
from anki_bar.session import Session


def lines(out: io.StringIO) -> list[dict]:
    return [json.loads(l) for l in out.getvalue().splitlines() if l.strip()]


def configured(col, monkeypatch, out=None, **raw):
    out = out or io.StringIO()
    monkeypatch.setattr(sync, "sync", lambda col, s: {"status": "loggedOut", "message": "m", "fullSync": None})
    srv = Server(col, Session(col), out)
    srv.handle(json.dumps({"id": 1, "cmd": "configure", "args": {"decks": [DECK], **raw}}))
    srv.wait_sync()
    return srv, out


def test_configure_then_state(deck_col, monkeypatch):
    srv, out = configured(deck_col, monkeypatch)
    msgs = lines(out)
    assert msgs[0] == {"id": 1, "ok": True, "result": None}
    states = [m["state"] for m in msgs if m.get("event") == "state"]
    assert states[0]["activeDeck"] == DECK
    assert states[-1]["status"] == "loggedOut"


def test_no_state_before_configure(deck_col):
    out = io.StringIO()
    srv = Server(deck_col, Session(deck_col), out)
    srv.tick()
    assert out.getvalue() == ""


def test_bad_requests(deck_col, monkeypatch):
    srv, out = configured(deck_col, monkeypatch)
    out.seek(0), out.truncate()
    srv.handle("not json")
    srv.handle(json.dumps({"id": 2, "cmd": "nope"}))
    msgs = lines(out)
    assert msgs[0]["ok"] is False and msgs[0]["id"] is None
    assert msgs[1]["ok"] is False and msgs[1]["id"] == 2


def test_answer_and_stale(deck_col, monkeypatch):
    srv, out = configured(deck_col, monkeypatch)
    card = [m for m in lines(out) if m.get("event")][-1]["state"]["card"]["id"]
    out.seek(0), out.truncate()
    srv.handle(json.dumps({"id": 3, "cmd": "answer", "args": {"cardId": card, "ease": 3}}))
    msgs = lines(out)
    assert msgs[0] == {"id": 3, "ok": True, "result": None}
    assert msgs[1]["state"]["card"]["id"] != card
    out.seek(0), out.truncate()
    srv.handle(json.dumps({"id": 4, "cmd": "answer", "args": {"cardId": card, "ease": 3}}))
    msgs = lines(out)
    assert msgs[0]["ok"] is False and msgs[0]["error"] == "stale card"
    assert msgs[1]["event"] == "state"


def test_set_deck_and_undo(deck_col, monkeypatch):
    srv, out = configured(deck_col, monkeypatch, decks=["Default", DECK])
    out.seek(0), out.truncate()
    srv.handle(json.dumps({"id": 5, "cmd": "setDeck", "args": {"name": DECK}}))
    srv.handle(json.dumps({"id": 6, "cmd": "undo"}))
    msgs = lines(out)
    assert msgs[0]["ok"] and msgs[1]["state"]["activeDeck"] == DECK
    assert msgs[2] == {"id": 6, "ok": True, "result": False}


def test_requests_queue_during_sync(deck_col, monkeypatch):
    srv, out = configured(deck_col, monkeypatch)
    card = [m for m in lines(out) if m.get("event")][-1]["state"]["card"]["id"]
    release = threading.Event()

    def slow_sync(col, s):
        release.wait(10)
        return {"status": "ready", "message": "", "fullSync": None}

    monkeypatch.setattr(sync, "sync", slow_sync)
    out.seek(0), out.truncate()
    srv.start_sync("test")
    srv.handle(json.dumps({"id": 7, "cmd": "answer", "args": {"cardId": card, "ease": 3}}))
    assert [m for m in lines(out) if "id" in m] == []
    release.set()
    srv.wait_sync()
    msgs = lines(out)
    kinds = [("state", m["state"]["status"]) if "event" in m else ("resp", m["id"]) for m in msgs]
    assert kinds[0] == ("state", "syncing")
    assert kinds[1] == ("state", "ready")
    assert kinds[2] == ("resp", 7)


def test_second_sync_is_noop(deck_col, monkeypatch):
    srv, out = configured(deck_col, monkeypatch)
    release = threading.Event()
    calls = []

    def slow_sync(col, s):
        calls.append(1)
        release.wait(10)
        return {"status": "ready", "message": "", "fullSync": None}

    monkeypatch.setattr(sync, "sync", slow_sync)
    srv.start_sync("a")
    srv.start_sync("b")
    release.set()
    srv.wait_sync()
    assert len(calls) == 1


def test_tick_emits_state_on_day_change(deck_col, monkeypatch):
    srv, out = configured(deck_col, monkeypatch)
    out.seek(0), out.truncate()
    srv.tick()
    assert lines(out) == []
    monkeypatch.setattr(srv.session, "day_cutoff", lambda: 1)
    srv.tick()
    assert lines(out)[0]["event"] == "state"


def test_tick_syncs_on_new_auth(deck_col, monkeypatch):
    srv, out = configured(deck_col, monkeypatch)
    started = []
    monkeypatch.setattr(srv, "start_sync", lambda reason: started.append(reason))
    paths.auth_path().write_text('{"hkey": "k"}')
    srv.tick()
    assert started


def test_tick_syncs_on_interval(deck_col, monkeypatch):
    clock = [0.0]
    out = io.StringIO()
    monkeypatch.setattr(sync, "sync", lambda col, s: {"status": "ready", "message": "", "fullSync": None})
    srv = Server(deck_col, Session(deck_col), out, now=lambda: clock[0])
    srv.handle(json.dumps({"id": 1, "cmd": "configure", "args": {"decks": [DECK], "syncIntervalMinutes": 1}}))
    srv.wait_sync()
    started = []
    monkeypatch.setattr(srv, "start_sync", lambda reason: started.append(reason))
    clock[0] = 30
    srv.tick()
    assert started == []
    clock[0] = 61
    srv.tick()
    assert started


def _read_json(proc, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        r, _, _ = select.select([proc.stdout], [], [], 0.5)
        if r:
            line = proc.stdout.readline()
            if line:
                return json.loads(line)
    raise TimeoutError("no output from serve")


def test_serve_subprocess(deck_col):
    deck_col.close()
    env = dict(os.environ, ANKI_BAR_TICK_SECONDS="1")
    proc = subprocess.Popen([sys.executable, "-m", "anki_bar", "serve"], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env)
    try:
        proc.stdin.write(json.dumps({"id": 1, "cmd": "configure", "args": {"decks": [DECK]}}) + "\n")
        proc.stdin.flush()
        msgs = [_read_json(proc) for _ in range(4)]  # response, state, syncing, final
        assert msgs[0]["id"] == 1 and msgs[0]["ok"]
        states = [m["state"] for m in msgs if m.get("event") == "state"]
        assert states[-1]["status"] == "loggedOut"
        card = states[-1]["card"]["id"]
        proc.stdin.write(json.dumps({"id": 2, "cmd": "answer", "args": {"cardId": card, "ease": 3}}) + "\n")
        proc.stdin.flush()
        assert _read_json(proc) == {"id": 2, "ok": True, "result": None}
        assert _read_json(proc)["state"]["unsyncedReviews"] == 1
        proc.stdin.close()
        assert proc.wait(timeout=10) == 0
    finally:
        if proc.poll() is None:
            proc.kill()


def test_exception_after_sync_keeps_server_responsive(deck_col, monkeypatch):
    srv, out = configured(deck_col, monkeypatch)
    real = srv.session.state
    calls = {"n": 0}

    def flaky(**kw):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("boom")
        return real(**kw)

    monkeypatch.setattr(srv.session, "state", flaky)
    srv.start_sync("t")
    srv.wait_sync()
    assert srv.syncing is False
    out.seek(0), out.truncate()
    srv.handle(json.dumps({"id": 9, "cmd": "undo"}))
    assert lines(out)[0]["id"] == 9


def test_unexpected_error_answers_instead_of_crashing(deck_col, monkeypatch):
    srv, out = configured(deck_col, monkeypatch)
    monkeypatch.setattr(srv.session, "undo", lambda: (_ for _ in ()).throw(RuntimeError("backend")))
    out.seek(0), out.truncate()
    srv.handle(json.dumps({"id": 10, "cmd": "undo"}))
    msg = lines(out)[0]
    assert msg["id"] == 10 and msg["ok"] is False and "backend" in msg["error"]


def test_tick_emits_when_due_changes(deck_col, monkeypatch):
    srv, out = configured(deck_col, monkeypatch)
    out.seek(0), out.truncate()
    srv.tick()
    assert lines(out) == []
    real = srv.session.state
    monkeypatch.setattr(srv.session, "state",
                        lambda **kw: {**real(**kw), "due": {"new": 0, "learning": 1, "review": 0}})
    srv.tick()
    assert lines(out)[0]["state"]["due"]["learning"] == 1


def test_protocol_stream_separates_stdout():
    import anki_bar.serve as serve_mod
    saved, saved_fd = sys.stdout, os.dup(1)
    try:
        stream = serve_mod.protocol_stream()
        assert sys.stdout is sys.stderr
        assert stream.fileno() not in (1, 2)
        assert os.path.samestat(os.fstat(1), os.fstat(2))
        stream.close()
    finally:
        os.dup2(saved_fd, 1)
        os.close(saved_fd)
        sys.stdout = saved


def test_link_decks_imported_after_successful_sync(deck_col, monkeypatch):
    from anki_bar import decks as decks_mod
    calls = []
    monkeypatch.setattr(sync, "sync", lambda col, s: calls.append("sync") or {"status": "ready", "message": "", "fullSync": None})
    monkeypatch.setattr(decks_mod, "ensure", lambda col, s: calls.append("ensure") or {"imported": ["X"], "errors": []})
    srv = Server(deck_col, Session(deck_col), io.StringIO())
    srv.handle(json.dumps({"id": 1, "cmd": "configure", "args": {"decks": [DECK]}}))
    srv.wait_sync()
    assert calls == ["sync", "ensure", "sync"]


def test_link_decks_not_imported_when_logged_out(deck_col, monkeypatch):
    from anki_bar import decks as decks_mod
    calls = []
    monkeypatch.setattr(sync, "sync", lambda col, s: {"status": "loggedOut", "message": "m", "fullSync": None})
    monkeypatch.setattr(decks_mod, "ensure", lambda col, s: calls.append("ensure"))
    srv = Server(deck_col, Session(deck_col), io.StringIO())
    srv.handle(json.dumps({"id": 1, "cmd": "configure", "args": {"decks": [DECK]}}))
    srv.wait_sync()
    assert calls == []


def test_lookup_and_set_limits_commands(deck_col, monkeypatch):
    srv, out = configured(deck_col, monkeypatch)
    out.seek(0), out.truncate()
    srv.handle(json.dumps({"id": 11, "cmd": "lookup", "args": {"text": "一下"}}))
    msgs = lines(out)
    assert msgs[0]["id"] == 11 and msgs[0]["ok"] and len(msgs[0]["result"]) >= 1
    assert len(msgs) == 1  # no state event for a lookup
    out.seek(0), out.truncate()
    srv.handle(json.dumps({"id": 12, "cmd": "setLimits", "args": {"newPerDay": 3, "reviewsPerDay": 30}}))
    msgs = lines(out)
    assert msgs[0]["ok"] and msgs[1]["state"]["limits"]["newPerDay"] == 3


def test_random_word_command(deck_col, monkeypatch):
    srv, out = configured(deck_col, monkeypatch)
    out.seek(0), out.truncate()
    srv.handle(json.dumps({"id": 13, "cmd": "randomWord"}))
    msgs = lines(out)
    assert msgs[0]["ok"] and msgs[0]["result"]["word"] and len(msgs) == 1


def test_serve_waits_for_collection_to_be_free(deck_col):
    """A new helper started while another still has the collection open (e.g. the bar
    reloaded the plugin) waits for it instead of crashing."""
    env = dict(os.environ, ANKI_BAR_TICK_SECONDS="60", ANKI_BAR_OPEN_WAIT="20")
    proc = subprocess.Popen([sys.executable, "-m", "anki_bar", "serve"], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    try:
        time.sleep(3)                      # deck_col still holds the collection
        assert proc.poll() is None, proc.stderr.read()
        deck_col.close()                   # the old helper lets go
        proc.stdin.write(json.dumps({"id": 1, "cmd": "configure", "args": {"decks": [DECK]}}) + "\n")
        proc.stdin.flush()
        assert _read_json(proc, timeout=30)["id"] == 1
        proc.stdin.close()
        assert proc.wait(timeout=15) == 0
    finally:
        if proc.poll() is None:
            proc.kill()


def test_serve_gives_up_clearly_if_never_free(deck_col):
    env = dict(os.environ, ANKI_BAR_OPEN_WAIT="2")
    r = subprocess.run([sys.executable, "-m", "anki_bar", "serve"], input="", text=True,
                       capture_output=True, env=env, timeout=30)
    assert r.returncode != 0
    assert "already open" in r.stderr and "Traceback" not in r.stderr
