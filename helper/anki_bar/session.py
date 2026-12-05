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
            else:
                out[nt_name] = mapping
        return out

    def _existing_decks(self) -> list[str]:
        return [d for d in self.settings.decks if self.col.decks.id_for_name(d) is not None]

    def apply_new_per_day(self) -> None:
        """Give each configured deck its own preset with the configured new-cards limit."""
        n = self.settings.new_per_day
        if n is None:
            return
        for name in self._existing_decks():
            did = self.col.decks.id_for_name(name)
            current = self.col.decks.config_dict_for_deck_id(did)
            preset_name = PRESET_PREFIX + name
            preset = next((c for c in self.col.decks.all_config() if c["name"] == preset_name), None)
            if preset is None:
                cid = self.col.decks.add_config_returning_id(preset_name, clone_from=current)
                preset = self.col.decks.get_config(cid)
            if preset["new"]["perDay"] != n:
                preset["new"]["perDay"] = n
                self.col.decks.update_config(preset)
            if current["id"] != preset["id"]:
                deck = self.col.decks.get(did)
                self.col.decks.set_config_id_for_deck_dict(deck, preset["id"])

    # ----- active deck -----

    def _saved_deck(self) -> str | None:
        try:
            return json.loads(paths.state_path().read_text()).get("activeDeck")
        except (OSError, ValueError, AttributeError):
            return None

    def active_deck(self) -> str | None:
        existing = self._existing_decks()
        saved = self._saved_deck()
        if saved in existing:
            return saved
        return existing[0] if existing else None

    def set_deck(self, name: str) -> None:
        if name not in self._existing_decks():
            raise ValueError(f"{name!r} is not one of the configured decks")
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
        mapping = self.mappings.get(nt["name"])
        template = card.template()
        note_fields = set(card.note().keys())
        if mapping and not all(f in note_fields for f in mapping.values()):
            mapping = None  # e.g. a note type that arrived by sync after configure
        layout = render.roles(mapping, template["qfmt"], template["afmt"]) if mapping else None
        if layout is None:
            question = card.question()
            answer = render.split_answer(card.answer())
            return {
                "id": card.id, "mapped": False, "intervals": intervals,
                "questionHtml": render.simplify_html(question, media),
                "answerHtml": render.simplify_html(answer, media),
                "audioQuestion": render.extract_audio(question, media),
                "audioAnswer": render.extract_audio(answer, media),
            }
        front, back = layout
        note = card.note()
        shown = set(front) | set(back)

        def field(role):
            return note[mapping[role]] if role in mapping and role in shown else None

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
            "id": card.id, "mapped": True, "intervals": intervals,
            "front": front, "back": back,
            "word": text_segments("word", "reading"),
            "reading": reading_segments("reading"),
            "meaning": text("meaning"),
            "audio": audio("audio"),
            "example": text_segments("example", "exampleReading"),
            "exampleReading": reading_segments("exampleReading"),
            "exampleMeaning": text("exampleMeaning"),
            "exampleAudio": audio("exampleAudio"),
        }
