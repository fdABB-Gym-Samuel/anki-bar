import json
from pathlib import Path

import pytest
from conftest import DECK

from anki_bar import paths, settings
from anki_bar.session import Session, StaleCard

STATE_KEYS = {"status", "message", "lastSync", "decks", "missingDecks", "activeDeck", "due",
              "nextDueIn", "card", "unsyncedReviews", "configErrors", "fullSync", "allDecks", "limits", "today"}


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
    assert s2.active_deck() == "Default"            # any existing deck may be picked
    paths.state_path().write_text(json.dumps({"activeDeck": "Gone"}))
    assert s2.active_deck() == DECK                 # a deck that no longer exists falls back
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


def _words(results):
    return ["".join(s["text"] for s in r["word"]) for r in results]


def test_lookup_exact_then_parts(deck_col):
    s = session_for(deck_col, {"decks": [DECK]})
    words = _words(s.lookup("一下"))
    assert words[0] == "一下"
    assert {"一", "下"} <= set(words)
    first = s.lookup("一下")[0]
    assert first["meaning"] and first["reading"] and first["audio"].endswith(".mp3")


def test_lookup_finds_words_containing_selection(deck_col):
    s = session_for(deck_col, {"decks": [DECK]})
    words = _words(s.lookup("些"))
    assert "一些" in words


def test_lookup_no_match_and_limit(deck_col):
    s = session_for(deck_col, {"decks": [DECK]})
    assert s.lookup("zzz") == []
    assert s.lookup("  ") == []
    assert len(s.lookup("一下", limit=2)) == 2


def test_set_limits(deck_col):
    s = session_for(deck_col, {"decks": [DECK]})
    s.set_limits(5, 50)
    conf = _deck_conf(deck_col, DECK)
    assert conf["name"] == f"anki-bar: {DECK}"
    assert (conf["new"]["perDay"], conf["rev"]["perDay"]) == (5, 50)
    assert s.state()["limits"] == {"newPerDay": 5, "reviewsPerDay": 50, "fromNix": False}
    s.set_limits(None, 60)
    assert _deck_conf(deck_col, DECK)["new"]["perDay"] == 5
    with pytest.raises(ValueError):
        s.set_limits(-1, None)


def test_limits_from_nix_flag(deck_col):
    s = session_for(deck_col, {"decks": [DECK], "newPerDay": 7})
    assert s.state()["limits"]["fromNix"] is True
    assert s.state()["limits"]["newPerDay"] == 7


def test_all_decks_and_set_any_deck(deck_col):
    did = deck_col.decks.id("Other")
    note = deck_col.new_note(deck_col.models.by_name("Basic"))
    note["Front"], note["Back"] = "F", "B"
    deck_col.add_note(note, did)
    s = session_for(deck_col, {"decks": [DECK]})
    st = s.state()
    assert "Other" in st["allDecks"] and DECK in st["allDecks"]
    s.set_deck("Other")
    assert s.state()["activeDeck"] == "Other"
    with pytest.raises(ValueError):
        s.set_deck("Does not exist")


def test_today_counts(deck_col):
    s = session_for(deck_col, {"decks": [DECK]})
    assert s.state()["today"] == {"reviewed": 0, "learned": 0, "dueTomorrow": 0}
    for ease in (4, 4):
        s.answer(s.state()["card"]["id"], ease)
    today = s.state()["today"]
    assert today["reviewed"] == 2 and today["learned"] == 2


def test_random_word_prefers_studied(deck_col):
    s = session_for(deck_col, {"decks": [DECK]})
    any_word = s.random_word()
    assert any_word is not None and any_word["word"] and any_word["meaning"]
    first = s.state()["card"]["id"]
    nid = deck_col.get_card(first).nid
    s.answer(first, 4)
    for _ in range(5):
        assert s.random_word()["noteId"] == nid   # the only studied note


def test_random_word_none_for_unmapped_or_empty(deck_col):
    assert session_for(deck_col, {"decks": ["Nope"]}).random_word() is None
    did = deck_col.decks.id("Plain")
    note = deck_col.new_note(deck_col.models.by_name("Basic"))
    note["Front"], note["Back"] = "F", "B"
    deck_col.add_note(note, did)
    assert session_for(deck_col, {"decks": ["Plain"]}).random_word() is None


def _clone_note_type(col, src_name, new_name, deck, word="一会儿"):
    nt = col.models.copy(col.models.by_name(src_name))
    nt["name"] = new_name
    col.models.update_dict(nt)
    note = col.new_note(col.models.by_name(new_name))
    for f in note.keys():
        note[f] = ""
    note["Hanzi"] = word
    note["ToneHanzi"] = word
    note["TonePinyin"] = "yí huìr"
    note["Meaning"] = "a moment"
    col.add_note(note, col.decks.id(deck))
    return note


def test_mapping_applies_to_note_type_with_same_fields(deck_col):
    _clone_note_type(deck_col, "HSKStory HSK 1 Recognition v1", "HSKStory HSK 2 Recognition v1", "HSK2")
    card = session_for(deck_col, {"decks": ["HSK2"]}).state()["card"]
    assert card["mapped"] is True
    assert card["front"] == ["word"]
    assert "".join(s["text"] for s in card["word"]) == "一会儿"


def test_mapping_not_applied_when_fields_missing(deck_col):
    did = deck_col.decks.id("Partial")
    nt = deck_col.models.new("Partial type")
    for f in ("Hanzi", "Meaning"):
        deck_col.models.add_field(nt, deck_col.models.new_field(f))
    t = deck_col.models.new_template("Card 1")
    t["qfmt"], t["afmt"] = "{{Hanzi}}", "{{Meaning}}"
    deck_col.models.add_template(nt, t)
    deck_col.models.add_dict(nt)
    note = deck_col.new_note(deck_col.models.by_name("Partial type"))
    note["Hanzi"], note["Meaning"] = "好", "good"
    deck_col.add_note(note, did)
    assert session_for(deck_col, {"decks": ["Partial"]}).state()["card"]["mapped"] is False


def test_inferred_mapping_used_by_lookup_and_random_word(deck_col):
    _clone_note_type(deck_col, "HSKStory HSK 1 Recognition v1", "HSKStory HSK 2 Recognition v1", "HSK2", word="一会儿")
    s = session_for(deck_col, {"decks": ["HSK2"]})
    assert "一会儿" in ["".join(x["text"] for x in r["word"]) for r in s.lookup("一会儿")]
    assert s.random_word() is not None


def test_a_cards_images_and_videos_come_with_it(deck_col):
    media = Path(deck_col.media.dir())
    for name in ("shot.webp", "clip.webm", "pic.png"):
        (media / name).write_bytes(b"x")
    note = deck_col.new_note(deck_col.models.by_name("Basic"))
    note["Front"] = "猫"
    note["Back"] = 'cat <img src="pic.png"><video src="clip.webm" poster="shot.webp"></video>'
    deck_col.add_note(note, deck_col.decks.id("Media"))
    card = session_for(deck_col, {"decks": ["Media"]}).state()["card"]
    assert [m["kind"] for m in card["media"]] == ["image", "video"]
    assert card["media"][1]["poster"].endswith("shot.webp")


def _wordfinch_note(col, deck):
    """A card as Wordfinch makes it (its note type, fields and templates)."""
    mm = col.models
    nt = mm.new("wordfinch")
    for f in ("Word", "Reading", "Meaning", "Sentence", "SentenceTranslation", "Screenshot", "Audio", "Source",
              "SentenceReading"):
        mm.add_field(nt, mm.new_field(f))
    t = mm.new_template("Recognition")
    t["qfmt"] = '<div class="word">{{Word}}</div>'
    t["afmt"] = ('{{FrontSide}}<hr id="answer">{{#Reading}}<div class="reading">{{Reading}}</div>{{/Reading}}'
                 '<div class="meaning">{{Meaning}}</div>{{Audio}}{{#Screenshot}}<div class="shot">{{Screenshot}}</div>'
                 '{{/Screenshot}}{{#Sentence}}<div class="sentence">{{Sentence}}</div>{{/Sentence}}'
                 '{{#SentenceReading}}<div>{{SentenceReading}}</div>{{/SentenceReading}}'
                 '{{#SentenceTranslation}}<div>{{SentenceTranslation}}</div>{{/SentenceTranslation}}'
                 '{{#Source}}<div class="source">{{Source}}</div>{{/Source}}')
    mm.add_template(nt, t)
    mm.add_dict(nt)
    media = Path(col.media.dir())
    for name in ("w-1.webp", "w-1.webm", "w-1-clip.webm"):
        (media / name).write_bytes(b"x")
    note = col.new_note(mm.by_name("wordfinch"))
    note["Word"] = "流利"
    note["Reading"] = 'liúlì <span class="tts">[anki:tts lang=zh_CN]流利[/anki:tts]</span>'
    note["Meaning"] = "fluent"
    note["Sentence"] = "说一口<b>流利</b>的中文"
    note["SentenceReading"] = "shuō yì kǒu liú lì de zhōng wén"
    note["SentenceTranslation"] = "speak fluent Chinese"
    note["Audio"] = "[sound:w-1.webm]"
    note["Screenshot"] = '<video src="w-1-clip.webm" poster="w-1.webp" controls playsinline preload="metadata"></video>'
    col.add_note(note, col.decks.id(deck))


def test_wordfinch_cards_are_mapped_with_the_clip_as_media(deck_col):
    _wordfinch_note(deck_col, "WF")
    card = session_for(deck_col, {"decks": ["WF"]}).state()["card"]
    assert card["mapped"] is True and card["front"] == ["word"]
    assert "".join(s["text"] for s in card["reading"]) == "liúlì"          # Anki's speech tag isn't text
    assert card["exampleMeaning"] == "speak fluent Chinese"
    assert "".join(s["text"] for s in card["exampleReading"]).replace(" ", "") == "shuōyìkǒuliúlìdezhōngwén"
    assert card["exampleAudio"].endswith("w-1.webm")
    assert card["media"] == [{"kind": "video", "path": str(Path(deck_col.media.dir()) / "w-1-clip.webm"),
                              "poster": str(Path(deck_col.media.dir()) / "w-1.webp")}]


def test_a_field_arriving_after_startup_brings_the_mapping_back(deck_col):
    _wordfinch_note(deck_col, "WF")
    mm = deck_col.models
    nt = mm.by_name("wordfinch")
    mm.remove_field(nt, next(f for f in nt["flds"] if f["name"] == "SentenceReading"))
    s = session_for(deck_col, {"decks": ["WF"]})               # started before the field came (by sync)
    assert s.state()["card"]["mapped"] is False and s.errors
    nt = mm.by_name("wordfinch")
    mm.add_field(nt, mm.new_field("SentenceReading"))
    mm.save(nt)
    assert s.state()["card"]["mapped"] is True                 # no restart needed
