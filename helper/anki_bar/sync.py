"""Sync policy: sync normally, download automatically only onto an empty collection,
and never overwrite either side without the user choosing (resolve_full)."""

import sys

from anki.collection import Collection, SyncAuth
from anki.errors import NetworkError, SyncError, SyncErrorKind
from anki.sync_pb2 import SyncCollectionResponse

from . import auth as authmod
from .session import Session

R = SyncCollectionResponse

LOGIN_HINT = "not logged in to AnkiWeb: run anki-bar login"


def _result(status: str, message: str = "", full_sync: str | None = None) -> dict:
    return {"status": status, "message": message, "fullSync": full_sync}


def _log(msg: str) -> None:
    print(f"anki-bar: {msg}", file=sys.stderr)


def _errors(fn):
    """Map Anki's sync errors to statuses."""
    def wrapped(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except SyncError as e:
            if e.kind == SyncErrorKind.AUTH:
                return _result("loggedOut", LOGIN_HINT)
            _log(f"sync failed: {e}")
            return _result("offline", str(e))
        except NetworkError as e:
            return _result("offline", str(e) or "AnkiWeb is unreachable")
    return wrapped


def _remember_endpoint(auth: SyncAuth, out) -> SyncAuth:
    if out.HasField("new_endpoint") and out.new_endpoint:
        auth = SyncAuth(hkey=auth.hkey, endpoint=out.new_endpoint)
        authmod.save(auth)
    return auth


def _full(col: Collection, session: Session, auth: SyncAuth, server_usn: int | None, upload: bool) -> None:
    col.close_for_full_sync()
    try:
        col.full_upload_or_download(auth=auth, server_usn=server_usn, upload=upload)
    finally:
        col.reopen(after_full_sync=True)
    if not upload:
        session.apply_new_per_day()


@_errors
def sync(col: Collection, session: Session) -> dict:
    auth = authmod.load()
    if auth is None:
        return _result("loggedOut", LOGIN_HINT)
    out = col.sync_collection(auth, sync_media=True)
    auth = _remember_endpoint(auth, out)
    if out.required == R.FULL_DOWNLOAD:
        _full(col, session, auth, out.server_media_usn, upload=False)
        return _result("ready")
    return _classify(col, session, auth, out)


FULL_KIND = {R.FULL_UPLOAD: "upload", R.FULL_SYNC: "both"}


def _classify(col: Collection, session: Session, auth: SyncAuth, out) -> dict:
    """Result for a sync response that needs no automatic action (or a user choice)."""
    kind = FULL_KIND.get(out.required)
    session.pending_full = kind
    if kind == "upload":
        return _result("fullSyncRequired", "AnkiWeb is empty; upload this collection?", "upload")
    if kind == "both":
        return _result("fullSyncRequired",
                       "This collection and AnkiWeb changed in ways that can't be merged; choose which to keep.",
                       "both")
    return _result("ready")


@_errors
def resolve_full(col: Collection, session: Session, direction: str) -> dict:
    if direction not in ("download", "upload"):
        raise ValueError("direction must be 'download' or 'upload'")
    auth = authmod.load()
    if auth is None:
        return _result("loggedOut", LOGIN_HINT)
    # Ask again first: the choice was made against what AnkiWeb looked like then.
    seen = session.pending_full
    out = col.sync_collection(auth, sync_media=False)
    auth = _remember_endpoint(auth, out)
    if out.required == R.FULL_DOWNLOAD:
        _full(col, session, auth, out.server_media_usn, upload=False)
        return _result("ready")
    now = FULL_KIND.get(out.required)
    if now is None or now != seen:
        return _classify(col, session, auth, out)   # nothing to choose any more, or a new choice
    if direction == "download" and now == "upload":
        raise ValueError("AnkiWeb is empty; only upload is possible")
    _full(col, session, auth, out.server_media_usn, upload=direction == "upload")
    session.pending_full = None
    return _result("ready")


def media_message(col: Collection) -> str:
    """An error from the background media sync, or ''."""
    try:
        status = col.media_sync_status()
    except Exception as e:  # noqa: BLE001 - reported, never fatal
        return f"media sync: {e}"
    err = getattr(status, "last_error", "") or ""
    return f"media sync: {err}" if err else ""
