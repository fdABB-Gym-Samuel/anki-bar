"""Turning note fields and card HTML into what the bar draws. Pure functions."""

import html as htmllib
import re
import unicodedata
from html.parser import HTMLParser
from pathlib import Path

from .mappings import ROLES

Segment = dict  # {"text": str, "tone": int}

_TONE_MARKS = {
    1: "āēīōūǖĀĒĪŌŪǕ",
    2: "áéíóúǘÁÉÍÓÚǗ",
    3: "ǎěǐǒǔǚǍĚǏǑǓǙ",
    4: "àèìòùǜÀÈÌÒÙǛ",
}
_MARK_TONE = {ch: t for t, chars in _TONE_MARKS.items() for ch in chars}

_SPAN = re.compile(r"<span\b[^>]*\bclass\s*=\s*[\"']([^\"']*)[\"'][^>]*>(.*?)</span>", re.S | re.I)
_TONE_CLASS = re.compile(r"\btone-?([0-5])\b")
_TAG = re.compile(r"<[^>]+>")
_SOUND = re.compile(r"\[sound:[^\]]*\]")
_AUDIO_ELEM = re.compile(r"<(audio|video)\b.*?</\1\s*>", re.S | re.I)
_AUDIO_SRC = re.compile(
    r"\[sound:([^\]]+)\]|<(?:audio|source)\b[^>]*?\bsrc\s*=\s*[\"']([^\"']+)[\"']", re.I)
# Anki's text-to-speech tag: Anki speaks it (a play button); here it's not text
TTS = re.compile(r"\[anki:tts[^\]]*\].*?\[/anki:tts\]", re.S)
_MEDIA_TAG = re.compile(r"<(img|video)\b([^>]*)>", re.I)
_ATTR = re.compile(r"""\b(src|poster)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", re.I)
_ANSWER_HR = re.compile(r"<hr\s+id\s*=\s*[\"']?answer[\"']?\s*/?>", re.I)
_FIELD_REF = re.compile(r"\{\{([#^/]?)([^}]+?)\}\}")
_SPECIAL_FIELDS = {"FrontSide", "Tags", "Deck", "Subdeck", "Card", "Type", "CardFlag"}


def is_cjk(ch: str) -> bool:
    return "CJK" in unicodedata.name(ch, "")


def strip_html(html: str) -> str:
    """Plain text: tags and audio removed, entities unescaped, whitespace collapsed."""
    text = _AUDIO_ELEM.sub("", html)
    text = _SOUND.sub("", text)
    text = TTS.sub("", text)
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    text = _TAG.sub("", text)
    text = htmllib.unescape(text).replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def tone_segments(html: str) -> list[Segment] | None:
    """Segments from `tone-N` / `toneN` span classes; None if there are none."""
    segs: list[Segment] = []
    found = False
    pos = 0
    for m in _SPAN.finditer(html):
        gap = strip_html(html[pos:m.start()])
        if gap:
            segs.append({"text": gap, "tone": 0})
        tone = _TONE_CLASS.search(m.group(1))
        text = strip_html(m.group(2))
        if tone:
            found = True
        if text:
            segs.append({"text": text, "tone": int(tone.group(1)) if tone else 0})
        pos = m.end()
    tail = strip_html(html[pos:])
    if tail:
        segs.append({"text": tail, "tone": 0})
    return segs if found else None


def _syllable_tone(syl: str) -> int:
    if syl and syl[-1] in "12345":
        return int(syl[-1])
    for ch in syl:
        if ch in _MARK_TONE:
            return _MARK_TONE[ch]
    return 0


def pinyin_segments(text: str) -> list[Segment]:
    """One segment per syllable (tone from marks or a trailing digit); punctuation is tone 0."""
    segs: list[Segment] = []
    for token in re.findall(r"[^\W\d_]+[1-5]?|\S", strip_html(text)):
        if token[0].isalpha():
            segs.append({"text": token, "tone": _syllable_tone(token)})
        else:
            segs.append({"text": token, "tone": 0})
    return segs


def align_hanzi(hanzi: str, reading: list[Segment]) -> list[Segment]:
    """One segment per character; CJK characters take their syllable's tone when counts match."""
    chars = [c for c in strip_html(hanzi) if not c.isspace()]
    syllables = [s for s in reading if s["text"][:1].isalpha()]
    cjk_count = sum(1 for c in chars if is_cjk(c))
    match = cjk_count == len(syllables)
    out: list[Segment] = []
    i = 0
    for c in chars:
        if is_cjk(c):
            out.append({"text": c, "tone": syllables[i]["tone"] if match else 0})
            i += 1
        else:
            out.append({"text": c, "tone": 0})
    return out


def extract_media(html: str, media_dir: Path) -> list[dict]:
    """The card's pictures and videos, in order: {"kind": "image"|"video", "path", "poster"} with absolute paths of
    files that exist. Images named "_…" belong to the template (a deck's logo), not the card: left out."""
    out: list[dict] = []
    seen: set[str] = set()

    def existing(name: str | None) -> str | None:
        if not name:
            return None
        name = htmllib.unescape(name).strip()
        if not name or name.startswith("_") or "/" in name or "\\" in name:
            return None
        path = Path(media_dir) / name
        return str(path) if path.is_file() else None

    for m in _MEDIA_TAG.finditer(html):
        attrs = {a.group(1).lower(): a.group(2) or a.group(3) or a.group(4) for a in _ATTR.finditer(m.group(2))}
        path = existing(attrs.get("src"))
        if path is None or path in seen:
            continue
        seen.add(path)
        kind = "video" if m.group(1).lower() == "video" else "image"
        out.append({"kind": kind, "path": path, "poster": existing(attrs.get("poster")) if kind == "video" else None})
    return out


def extract_audio(html: str, media_dir: Path) -> list[str]:
    """Absolute paths of existing audio files from [sound:], <audio src> and <source src>."""
    out: list[str] = []
    for m in _AUDIO_SRC.finditer(html):
        name = htmllib.unescape(m.group(1) or m.group(2)).strip()
        path = Path(media_dir) / name
        if path.is_file() and str(path) not in out:
            out.append(str(path))
    return out


_ALLOWED = {"b", "i", "u", "em", "strong", "br", "p", "div", "span", "font", "img",
            "table", "tr", "td", "th", "ruby", "rt", "rp", "hr", "sub", "sup"}
_DROP_WITH_CONTENT = {"script", "style", "audio", "video", "object", "iframe", "svg"}
_VOID = {"br", "img", "hr"}
_KEEP_ATTRS = {"font": {"color", "size", "face"}, "img": {"src"}}


class _Simplifier(HTMLParser):
    def __init__(self, media_dir: Path, max_image: int | None = None):
        super().__init__(convert_charrefs=False)
        self.media_dir = media_dir
        self.max_image = max_image
        self.out: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in _DROP_WITH_CONTENT:
            if tag not in _VOID:
                self.skip += 1
            return
        if self.skip or tag not in _ALLOWED:
            return
        kept = []
        for name, value in attrs:
            if name not in _KEEP_ATTRS.get(tag, set()) or value is None:
                continue
            if tag == "img" and name == "src":
                value = f"file://{self.media_dir}/{value}"
            kept.append(f' {name}="{htmllib.escape(value, quote=True)}"')
        if tag == "img" and self.max_image:
            # Qt rich text has no max-width; a fixed height keeps the aspect ratio.
            kept.append(f' height="{self.max_image}"')
        self.out.append(f"<{tag}{''.join(kept)}>")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in _DROP_WITH_CONTENT:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip or tag not in _ALLOWED or tag in _VOID:
            return
        self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(_SOUND.sub("", data))

    def handle_entityref(self, name):
        if not self.skip:
            self.out.append(f"&{name};")

    def handle_charref(self, name):
        if not self.skip:
            self.out.append(f"&#{name};")


def simplify_html(html: str, media_dir: Path, max_image: int | None = None) -> str:
    """Card HTML reduced to what Qt rich text shows; images made absolute; scripts/audio gone."""
    p = _Simplifier(Path(media_dir), max_image)
    p.feed(html)
    p.close()
    return "".join(p.out).strip()


def split_answer(answer_html: str) -> str:
    """The part of Anki's answer HTML after its `<hr id=answer>` marker."""
    m = _ANSWER_HR.search(answer_html)
    return answer_html[m.end():] if m else answer_html


def template_fields(fmt: str) -> set[str]:
    """Field names a card template references ({{F}}, {{#F}}, {{^F}}, {{/F}}, {{filter:F}})."""
    out = set()
    for m in _FIELD_REF.finditer(fmt):
        name = m.group(2).split(":")[-1].strip()
        if name and name not in _SPECIAL_FIELDS:
            out.add(name)
    return out


def roles(mapping: dict, qfmt: str, afmt: str) -> tuple[list[str], list[str]] | None:
    """(front roles, back roles) from where the template uses the mapped fields.

    None when no mapped field is on the front (the card falls back to HTML).
    """
    qf, af = template_fields(qfmt), template_fields(afmt)

    def used(role: str, fields: set[str]) -> bool:
        if mapping.get(role) in fields:
            return True
        return role == "word" and mapping.get("wordPlain") in fields

    front = [r for r in ROLES if r in mapping and used(r, qf)]
    if not front:
        return None
    back = [r for r in ROLES if r in mapping and (r in front or used(r, af))]
    return front, back
