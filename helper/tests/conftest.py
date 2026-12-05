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
