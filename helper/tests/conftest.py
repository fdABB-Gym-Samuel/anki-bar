import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

DECK = "HSK 3.0 (2026) – HSK 1 Vocabulary · HSKStory"


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    d = tmp_path / "data"
    monkeypatch.setenv("ANKI_BAR_DATA", str(d))
    from anki_bar import paths
    return paths.data_dir()


def import_deck(col):
    from anki.collection import ImportAnkiPackageRequest
    from anki.import_export_pb2 import ImportAnkiPackageOptions
    col.import_anki_package(ImportAnkiPackageRequest(
        package_path=os.environ["ANKI_BAR_TEST_DECK"],
        options=ImportAnkiPackageOptions(with_scheduling=False)))


@pytest.fixture
def deck_col(data_dir):
    from anki.collection import Collection
    from anki_bar import paths
    col = Collection(str(paths.collection_path()))
    import_deck(col)
    yield col
    if col.db:
        col.close()


def _free_port():
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def sync_server(tmp_path):
    """A local Anki sync server with user u / password p; yields its endpoint."""
    import socket
    import subprocess
    import time
    port = _free_port()
    env = dict(os.environ, SYNC_USER1="u:p", SYNC_BASE=str(tmp_path / "srv"),
               SYNC_HOST="127.0.0.1", SYNC_PORT=str(port))
    proc = subprocess.Popen([sys.executable, "-m", "anki.syncserver"], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + 20
    while True:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            if time.time() > deadline or proc.poll() is not None:
                proc.kill()
                raise RuntimeError("sync server did not start")
            time.sleep(0.1)
    yield f"http://127.0.0.1:{port}/"
    proc.terminate()
    proc.wait(timeout=10)


@pytest.fixture
def device(tmp_path, monkeypatch):
    """Open (or switch to) a named 'device': its own data dir and collection.

    Returns a function name -> Collection; switching sets ANKI_BAR_DATA.
    """
    from anki.collection import Collection
    cols = {}

    def get(name):
        monkeypatch.setenv("ANKI_BAR_DATA", str(tmp_path / f"dev-{name}"))
        if name not in cols:
            from anki_bar import paths
            cols[name] = Collection(str(paths.collection_path()))
        return cols[name]

    yield get
    for c in cols.values():
        if c.db:
            c.close()
