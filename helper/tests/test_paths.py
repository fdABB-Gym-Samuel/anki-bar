import os
from anki_bar import paths


def test_data_dir_env_override(tmp_path, monkeypatch):
    target = tmp_path / "x"
    monkeypatch.setenv("ANKI_BAR_DATA", str(target))
    d = paths.data_dir()
    assert d == target
    assert d.is_dir()
    assert (os.stat(d).st_mode & 0o777) == 0o700


def test_data_dir_xdg(tmp_path, monkeypatch):
    monkeypatch.delenv("ANKI_BAR_DATA", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "d"))
    assert paths.data_dir() == tmp_path / "d" / "anki-bar"


def test_file_paths(data_dir):
    assert paths.collection_path() == data_dir / "collection.anki2"
    assert paths.auth_path() == data_dir / "auth.json"
    assert paths.state_path() == data_dir / "state.json"


def test_deck_fixture(deck_col):
    from conftest import DECK
    assert len(deck_col.find_notes("")) == 300
    assert DECK in [d.name for d in deck_col.decks.all_names_and_ids()]
