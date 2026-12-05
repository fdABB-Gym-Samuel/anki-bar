import json

import pytest
from conftest import DECK

from anki_bar import paths, settings
from anki_bar.session import Session, StaleCard

STATE_KEYS = {"status", "message", "lastSync", "decks", "missingDecks", "activeDeck", "due",
              "nextDueIn", "card", "unsyncedReviews", "configErrors", "fullSync"}


def session_for(col, raw):
    s = Session(col)
    s.configure(*settings.parse(raw))
    return s


def test_state_shape_and_first_card(deck_col):
    st = session_for(deck_col, {"decks": [DECK]}).state()
    assert set(st) == STATE_KEYS
    assert st["status"] == "ready" and st["fullSync"] is None
    card = st["card"]
    assert card["mapped"] is True
    assert card["front"] == ["word"]
    assert "".join(s["text"] for s in card["word"])
    assert any(s["tone"] for s in card["reading"])
    assert len(card["intervals"]) == 4
    assert card["audio"] and card["audio"].endswith(".mp3")
    assert st["due"]["new"] > 0
    assert st["activeDeck"] == DECK


def test_state_extra_passthrough(deck_col):
    st = session_for(deck_col, {"decks": [DECK]}).state(
        status="fullSyncRequired", message="m", fullSync="both", lastSync="t")
    assert (st["status"], st["message"], st["fullSync"], st["lastSync"]) == ("fullSyncRequired", "m", "both", "t")


def test_answer_advances(deck_col):
    s = session_for(deck_col, {"decks": [DECK]})
    first = s.state()["card"]["id"]
    s.answer(first, 3)
    st = s.state()
    assert st["card"]["id"] != first
    assert st["unsyncedReviews"] == 1


def test_answer_stale_card_rejected(deck_col):
    s = session_for(deck_col, {"decks": [DECK]})
    top = s.state()["card"]["id"]
    with pytest.raises(StaleCard):
        s.answer(top + 999999, 3)
    assert s.state()["card"]["id"] == top
    with pytest.raises(ValueError):
        s.answer(top, 5)


def test_undo_restores(deck_col):
    s = session_for(deck_col, {"decks": [DECK]})
    top = s.state()["card"]["id"]
    s.answer(top, 3)
    assert s.undo() is True
    st = s.state()
    assert st["card"]["id"] == top
    assert st["unsyncedReviews"] == 0


def test_set_deck_persists_and_falls_back(deck_col):
    s = session_for(deck_col, {"decks": ["Default", DECK]})
    s.set_deck("Default")
    assert json.loads(paths.state_path().read_text())["activeDeck"] == "Default"
    assert s.active_deck() == "Default"
    s2 = session_for(deck_col, {"decks": [DECK]})
    assert s2.active_deck() == DECK
    with pytest.raises(ValueError):
        s.set_deck("Nope")


def test_missing_deck_reported(deck_col):
    st = session_for(deck_col, {"decks": ["Nope", DECK]}).state()
    assert st["missingDecks"] == ["Nope"]
    assert st["decks"] == [DECK]
    assert st["activeDeck"] == DECK


def test_no_existing_deck(deck_col):
    st = session_for(deck_col, {"decks": ["Nope"]}).state()
    assert st["activeDeck"] is None and st["card"] is None and st["nextDueIn"] is None
    assert st["due"] == {"new": 0, "learning": 0, "review": 0}


def test_all_done_state(deck_col):
    st = session_for(deck_col, {"decks": [DECK], "newPerDay": 0}).state()
    assert st["card"] is None
    assert st["due"] == {"new": 0, "learning": 0, "review": 0}
    assert st["nextDueIn"] > 0


def _deck_conf(col, name):
    return col.decks.config_dict_for_deck_id(col.decks.id_for_name(name))


def test_new_per_day_preset(deck_col):
    before = _deck_conf(deck_col, DECK)
    session_for(deck_col, {"decks": [DECK], "newPerDay": 7})
    conf = _deck_conf(deck_col, DECK)
    assert conf["name"] == f"anki-bar: {DECK}"
    assert conf["new"]["perDay"] == 7
    assert conf["rev"]["perDay"] == before["rev"]["perDay"]
    n_configs = len(deck_col.decks.all_config())
    session_for(deck_col, {"decks": [DECK], "newPerDay": 9})
    assert len(deck_col.decks.all_config()) == n_configs
    assert _deck_conf(deck_col, DECK)["new"]["perDay"] == 9


def test_new_per_day_absent_untouched(deck_col):
    before = _deck_conf(deck_col, DECK)["id"]
    session_for(deck_col, {"decks": [DECK]})
    assert _deck_conf(deck_col, DECK)["id"] == before


def test_settings_parse_errors():
    s, errors = settings.parse({})
    assert errors == ["settings.decks must list at least one deck"]
    s, errors = settings.parse({"decks": [DECK], "syncIntervalMinutes": "x"})
    assert s.sync_interval_minutes == 10 and len(errors) == 1
    s, errors = settings.parse({"decks": [DECK], "newPerDay": 20, "autoplayAudio": False})
    assert (s.new_per_day, s.autoplay_audio, s.tone_colors, errors) == (20, False, True, [])


def test_bad_mapping_reported_and_falls_back(deck_col):
    raw = {"decks": [DECK], "mappings": {"HSKStory HSK 1 Recognition v1": {"word": "Nope", "wordPlain": "Hanzi2"}}}
    st = session_for(deck_col, raw).state()
    assert any("Nope" in e for e in st["configErrors"])
    assert st["card"]["mapped"] is False


def test_unmapped_note_type_html(deck_col):
    did = deck_col.decks.id(" Plain".strip())
    note = deck_col.new_note(deck_col.models.by_name("Basic"))
    note["Front"], note["Back"] = "<b>F</b>", "B"
    deck_col.add_note(note, did)
    card = session_for(deck_col, {"decks": ["Plain"]}).state()["card"]
    assert card["mapped"] is False
    assert "<b>F</b>" in card["questionHtml"]
    assert "F" not in card["answerHtml"] and "B" in card["answerHtml"]


def test_undo_only_undoes_answers(deck_col):
    s = session_for(deck_col, {"decks": ["Default", DECK], "newPerDay": 3})
    s.set_deck(DECK)
    s.state()
    assert s.undo() is False
    top = s.state()["card"]["id"]
    s.answer(top, 3)
    s.set_deck("Default")
    s.set_deck(DECK)
    assert s.undo() is True
    assert s.state()["card"]["id"] == top
    assert s.undo() is False


def test_mapping_for_later_note_type_with_bad_field_falls_back(deck_col):
    raw = {"decks": ["Plain"], "mappings": {"Later": {"word": "Typo", "wordPlain": "Front"}}}
    s = session_for(deck_col, raw)
    nt = deck_col.models.copy(deck_col.models.by_name("Basic"))
    nt["name"] = "Later"
    deck_col.models.update_dict(nt)
    note = deck_col.new_note(deck_col.models.by_name("Later"))
    note["Front"], note["Back"] = "F", "B"
    deck_col.add_note(note, deck_col.decks.id("Plain"))
    card = s.state()["card"]
    assert card["mapped"] is False
