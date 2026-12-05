"""`anki-bar serve`: JSON lines over stdin/stdout for the bar.

Request:  {"id": n, "cmd": "...", "args": {...}}
Response: {"id": n, "ok": true, "result": ...} | {"id": n, "ok": false, "error": "..."}
Event:    {"event": "state", "state": {...}}

The collection is locked for the whole of a sync, so syncs run on a worker
thread and requests that arrive meanwhile wait, in order, until it's done.
"""

import json
import os
import selectors
import signal
import sys
import threading
import time
from datetime import datetime, timezone

from anki.collection import Collection

from . import auth, paths, settings, sync
from .session import Session, StaleCard


def _log(msg: str) -> None:
    print(f"anki-bar: {msg}", file=sys.stderr, flush=True)


class Server:
    def __init__(self, col: Collection, session: Session, out, now=time.monotonic):
        self.col = col
        self.session = session
        self.out = out
        self.now = now
        self.lock = threading.RLock()
        self.configured = False
        self.syncing = False
        self.pending: list[str] = []
        self.thread: threading.Thread | None = None
        self.result = {"status": "ready", "message": "", "fullSync": None}
        self.last_sync_iso: str | None = None
        self.last_sync_at = now()
        self.last_state: dict | None = None
        self.cutoff: int | None = None
        self.auth_mtime: float | None = None
        self.media_msg = ""
        self._after_response: list = []

    # ----- output -----

    def _write(self, obj: dict) -> None:
        self.out.write(json.dumps(obj, ensure_ascii=False) + "\n")
        self.out.flush()

    def _state(self) -> dict:
        message = self.result["message"]
        if self.media_msg:
            message = f"{message}; {self.media_msg}" if message else self.media_msg
        return self.session.state(status=self.result["status"], message=message,
                                  fullSync=self.result["fullSync"], lastSync=self.last_sync_iso)

    def emit_state(self) -> None:
        self.last_state = self._state()
        self.cutoff = self.session.day_cutoff()
        self._write({"event": "state", "state": self.last_state})

    # ----- requests -----

    def handle(self, line: str) -> None:
        with self.lock:
            if self.syncing:
                self.pending.append(line)
                return
            self._process(line)

    def _process(self, line: str) -> None:
        try:
            req = json.loads(line)
            if not isinstance(req, dict):
                raise ValueError("request must be an object")
        except ValueError as e:
            self._write({"id": None, "ok": False, "error": f"bad request: {e}"})
            return
        rid, cmd, args = req.get("id"), req.get("cmd"), req.get("args") or {}
        handler = getattr(self, f"_cmd_{cmd}", None) if isinstance(cmd, str) else None
        self._after_response = []
        if handler is None:
            self._write({"id": rid, "ok": False, "error": f"unknown command {cmd!r}"})
            return
        try:
            result, emit = handler(args)
        except StaleCard:
            self._write({"id": rid, "ok": False, "error": "stale card"})
            self.emit_state()
            return
        except (ValueError, KeyError, TypeError) as e:
            self._write({"id": rid, "ok": False, "error": str(e)})
            return
        self._write({"id": rid, "ok": True, "result": result})
        if emit:
            self.emit_state()
        for action in self._after_response:
            action()

    def _cmd_configure(self, args):
        s, errors = settings.parse(args)
        for e in errors:
            _log(e)
        self.session.configure(s, errors)
        first = not self.configured
        self.configured = True
        self.auth_mtime = auth.mtime()
        if first:  # after the response and first state: the startup sync
            self._after_response.append(lambda: self.start_sync("startup"))
        return None, True

    def _cmd_setDeck(self, args):
        self.session.set_deck(args["name"])
        return None, True

    def _cmd_answer(self, args):
        self.session.answer(int(args["cardId"]), int(args["ease"]))
        return None, True

    def _cmd_undo(self, args):
        return self.session.undo(), True

    def _cmd_sync(self, args):
        self._after_response.append(lambda: self.start_sync("requested"))
        return None, False

    def _cmd_resolveFullSync(self, args):
        direction = args.get("direction")
        if self.result["status"] != "fullSyncRequired":
            raise ValueError("no full sync is pending")
        if direction not in ("download", "upload"):
            raise ValueError("direction must be 'download' or 'upload'")
        if direction == "download" and self.result["fullSync"] == "upload":
            raise ValueError("AnkiWeb is empty; only upload is possible")
        self._after_response.append(
            lambda: self.start_sync("resolve", lambda: sync.resolve_full(self.col, self.session, direction)))
        return None, False

    # ----- sync -----

    def start_sync(self, reason: str, op=None) -> None:
        with self.lock:
            if self.syncing or not self.configured:
                return
            self.syncing = True
            _log(f"sync ({reason})")
            base = self.last_state or self._state()
            self._write({"event": "state", "state": {**base, "status": "syncing", "message": ""}})
            op = op or (lambda: sync.sync(self.col, self.session))
            self.thread = threading.Thread(target=self._run_sync, args=(op,), daemon=True)
            self.thread.start()

    def _run_sync(self, op) -> None:
        try:
            result = op()
        except Exception as e:  # noqa: BLE001 - never let the helper die on a sync
            _log(f"sync crashed: {e!r}")
            result = {"status": "error", "message": str(e), "fullSync": None}
        with self.lock:
            self.result = result
            self.last_sync_at = self.now()
            if result["status"] in ("ready", "fullSyncRequired"):
                self.last_sync_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self.auth_mtime = auth.mtime()
            self.emit_state()
            while self.pending:
                self._process(self.pending.pop(0))
            self.syncing = False

    def wait_sync(self, timeout: float = 60) -> None:
        t = self.thread
        if t is not None:
            t.join(timeout)

    # ----- periodic -----

    def tick(self) -> None:
        with self.lock:
            if not self.configured or self.syncing:
                return
            media = sync.media_message(self.col)
            changed = media != self.media_msg
            self.media_msg = media
            if changed or self.session.day_cutoff() != self.cutoff:
                self.emit_state()
            mtime = auth.mtime()
            if mtime is not None and mtime != self.auth_mtime:
                self.auth_mtime = mtime
                self.start_sync("new login")
                return
            interval = self.session.settings.sync_interval_minutes
            if interval > 0 and self.now() - self.last_sync_at >= interval * 60:
                self.start_sync("interval")

    # ----- main loop -----

    def run(self, stdin) -> None:
        tick_seconds = float(os.environ.get("ANKI_BAR_TICK_SECONDS", "60"))
        sel = selectors.DefaultSelector()
        sel.register(stdin, selectors.EVENT_READ)
        next_tick = time.monotonic() + tick_seconds
        buf = b""
        fd = stdin.fileno()
        while True:
            timeout = max(0.0, next_tick - time.monotonic())
            if sel.select(timeout):
                chunk = os.read(fd, 65536)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if line.strip():
                        self.handle(line.decode("utf-8", "replace"))
            if time.monotonic() >= next_tick:
                self.tick()
                next_tick = time.monotonic() + tick_seconds
        self.wait_sync()


def main() -> int:
    col = Collection(str(paths.collection_path()))
    session = Session(col)
    server = Server(col, session, sys.stdout)

    def on_term(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, on_term)
    try:
        server.run(sys.stdin)
    except KeyboardInterrupt:
        server.wait_sync()
    finally:
        with server.lock:
            if col.db:
                col.close()
    return 0
