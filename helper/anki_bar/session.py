"""Everything the bar asks of the collection: decks, due counts, the next card, answers."""

import json
import os
import time

from anki.collection import Collection
from anki.scheduler.v3 import CardAnswer

from . import paths, render
from .settings import Settings

RATINGS = {1: CardAnswer.AGAIN, 2: CardAnswer.HARD, 3: CardAnswer.GOOD, 4: CardAnswer.EASY}
PRESET_PREFIX = "anki-bar: "
MAX_IMAGE = 160   # px: images in unmapped cards are capped to this height


class StaleCard(Exception):
    """The card being answered is no longer the next one (e.g. answered elsewhere)."""


class Session:
    def __init__(self, col: Collection):
        self.col = col
        self.settings = Settings()
        self.errors: list[str] = []
        self.mappings: dict = {}
        self._answers = 0          # answers made here that may be undone
        self._answer_label = None  # Anki's undo label for an answer
        self.pending_full: str | None = None  # "upload" | "both" while a full sync awaits a choice

    # ----- configuration -----

    def configure(self, settings: Settings, errors: list[str]) -> None:
        self.settings = settings
        self._parse_errors = list(errors)
        self.errors = list(errors)
        self.mappings = self._valid_mappings(settings.mappings)
        self.apply_new_per_day()

    def refresh(self) -> None:
        """Re-check mappings and newPerDay, e.g. after decks or note types arrived."""
        self.configure(self.settings, self._parse_errors)

    def _valid_mappings(self, maps: dict) -> dict:
        out = {}
        for nt_name, mapping in maps.items():
            nt = self.col.models.by_name(nt_name)
            if nt is None:
                out[nt_name] = mapping  # unused unless that note type appears later
                continue
            fields = {f["name"] for f in nt["flds"]}
            bad = [f for r, f in mapping.items() if f not in fields]
            if bad:
                self.errors.append(
                    f"mapping for {nt_name!r}: field(s) {', '.join(map(repr, bad))} not in the note type; "
                    "showing its cards as HTML")
            # kept either way: each card is checked against its note's fields, so a field that arrives later
            # (by sync) is used without a restart
            out[nt_name] = mapping
        return out

    def _mapping_for(self, nt: dict) -> dict | None:
        """The mapping for a note type: its own by name, else one whose fields it all has.

        So HSKStory's HSK 2 (3, …) note types use the HSK 1 mapping: same fields,
        different name. A mapping needs at least 3 fields to be applied this way."""
        own = self.mappings.get(nt["name"])
        if own is not None:
            return own
        fields = {f["name"] for f in nt["flds"]}
        for mapping in self.mappings.values():
            if len(set(mapping.values())) >= 3 and set(mapping.values()) <= fields:
                return mapping
        return None

    def _mapped_note_types(self) -> list[tuple[str, dict]]:
        """(name, mapping) for every note type in the collection that has a mapping."""
        out = []
        for nt in self.col.models.all():
            mapping = self._mapping_for(nt)
            if mapping is not None:
                out.append((nt["name"], mapping))
        return out

    def _existing_decks(self) -> list[str]:
        return [d for d in self.settings.decks if self.col.decks.id_for_name(d) is not None]

    def _own_preset(self, name: str) -> dict:
        """The deck's own options preset `anki-bar: <deck>` (cloned from its current one).

        Changing it never affects other decks that shared the old preset."""
        did = self.col.decks.id_for_name(name)
        current = self.col.decks.config_dict_for_deck_id(did)
        preset_name = PRESET_PREFIX + name
        preset = next((c for c in self.col.decks.all_config() if c["name"] == preset_name), None)
        if preset is None:
            cid = self.col.decks.add_config_returning_id(preset_name, clone_from=current)
            preset = self.col.decks.get_config(cid)
        if current["id"] != preset["id"]:
            self.col.decks.set_config_id_for_deck_dict(self.col.decks.get(did), preset["id"])
        return preset

    def _set_limits_for(self, name: str, new_per_day: int | None, reviews_per_day: int | None) -> None:
        preset = self._own_preset(name)
        changed = False
        if new_per_day is not None and preset["new"]["perDay"] != new_per_day:
            preset["new"]["perDay"] = new_per_day
            changed = True
        if reviews_per_day is not None and preset["rev"]["perDay"] != reviews_per_day:
            preset["rev"]["perDay"] = reviews_per_day
            changed = True
        if changed:
            self.col.decks.update_config(preset)

    def apply_new_per_day(self) -> None:
        """Give each configured deck its own preset with the configured new-cards limit."""
        n = self.settings.new_per_day
        if n is None:
            return
        for name in self._existing_decks():
            self._set_limits_for(name, n, None)

    def set_limits(self, new_per_day: int | None, reviews_per_day: int | None) -> None:
        """Daily limits for the active deck (from the review window). Synced like any option."""
        for v in (new_per_day, reviews_per_day):
            if v is not None and (not isinstance(v, int) or isinstance(v, bool) or v < 0 or v > 9999):
                raise ValueError("limits must be whole numbers from 0 to 9999")
        deck = self.active_deck()
        if deck is None:
            raise ValueError("no deck to set limits for")
        self._set_limits_for(deck, new_per_day, reviews_per_day)

    def limits(self) -> dict | None:
        deck = self.active_deck()
        if deck is None:
            return None
        conf = self.col.decks.config_dict_for_deck_id(self.col.decks.id_for_name(deck))
        return {"newPerDay": conf["new"]["perDay"], "reviewsPerDay": conf["rev"]["perDay"],
                "fromNix": self.settings.new_per_day is not None and deck in self.settings.decks}

    def all_decks(self) -> list[str]:
        """Every deck in the collection (the deck picker lists these after the configured ones)."""
        names = sorted(d.name for d in self.col.decks.all_names_and_ids())
        if "Default" in names and not self.col.find_cards('"deck:Default" -"deck:Default::*"'):
            names.remove("Default")
        return names

    # ----- active deck -----

    def _saved_deck(self) -> str | None:
        try:
            return json.loads(paths.state_path().read_text()).get("activeDeck")
        except (OSError, ValueError, AttributeError):
            return None

    def active_deck(self) -> str | None:
        existing = self._existing_decks()
        saved = self._saved_deck()
        if saved is not None and self.col.decks.id_for_name(saved) is not None:
            return saved
        return existing[0] if existing else None

    def set_deck(self, name: str) -> None:
        if self.col.decks.id_for_name(name) is None:
            raise ValueError(f"there is no deck called {name!r}")
        tmp = paths.state_path().with_suffix(".tmp")
        tmp.write_text(json.dumps({"activeDeck": name}))
        os.replace(tmp, paths.state_path())

    # ----- scheduling -----

    def _queue(self):
        deck = self.active_deck()
        if deck is None:
            return None
        did = self.col.decks.id_for_name(deck)
        if self.col.decks.get_current_id() != did:
            self.col.decks.select(did)
        return self.col.sched.get_queued_cards(fetch_limit=1)

    def answer(self, card_id: int, ease: int) -> None:
        if ease not in RATINGS:
            raise ValueError("ease must be 1, 2, 3 or 4")
        q = self._queue()
        if q is None or not q.cards or q.cards[0].card.id != card_id:
            raise StaleCard()
        top = q.cards[0]
        card = self.col.get_card(top.card.id)
        card.start_timer()
        self.col.sched.answer_card(
            self.col.sched.build_answer(card=card, states=top.states, rating=RATINGS[ease]))
        self._answers += 1
        self._answer_label = self.col.undo_status().undo

    def undo(self) -> bool:
        """Undo the last answer made here, if it is still the newest undo step."""
        top = self.col.undo_status().undo
        if self._answers and top and top == self._answer_label:
            self.col.undo()
            self._answers -= 1
            return True
        return False

    def day_cutoff(self) -> int:
        return self.col.sched.day_cutoff

    # ----- state -----

    def state(self, status: str = "ready", message: str = "", **extra) -> dict:
        existing = self._existing_decks()
        q = self._queue()
        due = {"new": 0, "learning": 0, "review": 0}
        card = None
        if q is not None:
            due = {"new": q.new_count, "learning": q.learning_count, "review": q.review_count}
            if q.cards:
                card = self._card(q.cards[0])
        return {
            "status": status,
            "message": message,
            "lastSync": extra.get("lastSync"),
            "decks": existing,
            "missingDecks": [d for d in self.settings.decks if d not in existing],
            "activeDeck": self.active_deck(),
            "due": due,
            "nextDueIn": None if card else self._next_due_in(),
            "card": card,
            "unsyncedReviews": self.col.db.scalar("select count() from revlog where usn = -1"),
            "configErrors": list(self.errors),
            "fullSync": extra.get("fullSync"),
            "allDecks": self.all_decks(),
            "limits": self.limits(),
            "today": self.today(),
        }

    def _next_due_in(self) -> int | None:
        deck = self.active_deck()
        if deck is None:
            return None
        dids = self.col.decks.deck_and_child_ids(self.col.decks.id_for_name(deck))
        ids = ",".join(str(int(d)) for d in dids)
        if not self.col.db.scalar(f"select count() from cards where did in ({ids})"):
            return None
        now = int(time.time())
        learn = self.col.db.scalar(f"select min(due) from cards where queue = 1 and did in ({ids})")
        if learn and learn > now:
            return int(learn - now)
        return max(1, int(self.day_cutoff() - now))

    def _card(self, queued) -> dict:
        card = self.col.get_card(queued.card.id)
        media = self.col.media.dir()
        intervals = list(self.col.sched.describe_next_states(queued.states))
        nt = card.note_type()
        mapping = self._mapping_for(nt)
        template = card.template()
        note_fields = set(card.note().keys())
        if mapping and not all(f in note_fields for f in mapping.values()):
            mapping = None  # e.g. a note type that arrived by sync after configure
        layout = render.roles(mapping, template["qfmt"], template["afmt"]) if mapping else None
        # pictures and videos on the back (the answer shows the front too): a tab after the reveal
        shown = render.extract_media(card.answer(), media)
        if layout is None:
            question = card.question()
            answer = render.split_answer(card.answer())
            return {
                "id": card.id, "mapped": False, "intervals": intervals, "media": shown,
                "questionHtml": render.simplify_html(question, media, max_image=MAX_IMAGE),
                "answerHtml": render.simplify_html(answer, media, max_image=MAX_IMAGE),
                "audioQuestion": render.extract_audio(question, media),
                "audioAnswer": render.extract_audio(answer, media),
            }
        front, back = layout
        return {
            "id": card.id, "mapped": True, "intervals": intervals, "media": shown,
            "front": front, "back": back,
            **self._roles_view(card.note(), mapping, set(front) | set(back)),
        }

    def _roles_view(self, note, mapping: dict, shown: set) -> dict:
        """The mapped roles of a note, ready to draw (roles not in `shown` are None)."""
        media = self.col.media.dir()

        def field(role):
            # without Anki's speech tag (Wordfinch's reading has one): Anki speaks it, here it'd be text
            return render.TTS.sub("", note[mapping[role]]) if role in mapping and role in shown else None

        def text_segments(role, reading_role):
            value = field(role)
            if value is None:
                return None
            segs = render.tone_segments(value)
            if segs is not None:
                return segs
            reading = field(reading_role)
            return render.align_hanzi(value, render.pinyin_segments(reading) if reading else [])

        def reading_segments(role):
            value = field(role)
            if value is None:
                return None
            return render.tone_segments(value) or render.pinyin_segments(value)

        def text(role):
            value = field(role)
            return render.strip_html(value) if value is not None else None

        def audio(role):
            value = field(role)
            found = render.extract_audio(value, media) if value is not None else []
            return found[0] if found else None

        return {
            "word": text_segments("word", "reading"),
            "reading": reading_segments("reading"),
            "meaning": text("meaning"),
            "audio": audio("audio"),
            "example": text_segments("example", "exampleReading"),
            "exampleReading": reading_segments("exampleReading"),
            "exampleMeaning": text("exampleMeaning"),
            "exampleAudio": audio("exampleAudio"),
        }

    # ----- lookup -----

    def lookup(self, text: str, limit: int = 8) -> list[dict]:
        """Notes (of mapped note types) whose word matches a selection.

        Order: the exact word, then words that contain the selection, then words the
        selection contains, in the order they appear in it (longer first)."""
        q = render.strip_html(text or "").strip()
        if not q:
            return []
        scored = {}
        for nt_name, mapping in self._mapped_note_types():
            if "word" not in mapping:
                continue
            key_field = mapping.get("wordPlain") or mapping["word"]
            escaped = nt_name.replace("\\", "\\\\").replace('"', '\\"')
            for nid in self.col.find_notes(f'"note:{escaped}"'):
                note = self.col.get_note(nid)
                if not all(f in note.keys() for f in mapping.values()):
                    continue
                word = render.strip_html(note[key_field])
                if not word:
                    continue
                if word == q:
                    rank = (0, 0, 0)
                elif q in word:
                    rank = (1, len(word), 0)
                elif word in q:
                    rank = (2, q.find(word), -len(word))
                else:
                    continue
                if word not in scored or rank < scored[word][0]:
                    scored[word] = (rank, note, mapping)
        best = sorted(scored.values(), key=lambda r: r[0])[:limit]
        return [{"noteId": note.id, **self._roles_view(note, mapping, set(mapping))}
                for _, note, mapping in best]

    # ----- idle tile -----

    def _deck_search(self) -> str | None:
        deck = self.active_deck()
        if deck is None:
            return None
        return '"deck:' + deck.replace("\\", "\\\\").replace('"', '\\"') + '"'

    def today(self) -> dict:
        """Today's numbers for the active deck (shown when nothing is due)."""
        search = self._deck_search()
        if search is None:
            return {"reviewed": 0, "learned": 0, "dueTomorrow": 0}
        cids = self.col.find_cards(search)
        if not cids:
            return {"reviewed": 0, "learned": 0, "dueTomorrow": 0}
        ids = ",".join(str(int(c)) for c in cids)
        start_ms = (self.day_cutoff() - 86400) * 1000
        return {
            "reviewed": self.col.db.scalar(f"select count() from revlog where id > ? and cid in ({ids})", start_ms),
            "learned": self.col.db.scalar(f"select count() from cards where type != 0 and id in ({ids})"),
            "dueTomorrow": len(self.col.find_cards(f"{search} prop:due=1")),
        }

    def random_word(self) -> dict | None:
        """A random word you've already studied in the active deck (any word if none yet),
        drawn in the mapped style; None for decks without a field mapping."""
        import random
        search = self._deck_search()
        if search is None:
            return None
        mapped = [n for n, _ in self._mapped_note_types()]
        if not mapped:
            return None
        types = " or ".join('"note:' + n.replace('"', '\\"') + '"' for n in mapped)
        for extra in ("-is:new", ""):
            nids = self.col.find_notes(f"{search} ({types}) {extra}".strip())
            if nids:
                note = self.col.get_note(random.choice(nids))
                mapping = self._mapping_for(note.note_type())
                if all(f in note.keys() for f in mapping.values()):
                    return {"noteId": note.id, **self._roles_view(note, mapping, set(mapping))}
        return None
