"""The plugin settings from home-manager, parsed and checked."""

from dataclasses import dataclass, field

from . import mappings


@dataclass
class Settings:
    decks: list[str] = field(default_factory=list)
    deck_sources: dict[str, str] = field(default_factory=dict)  # deck name -> .apkg url or absolute path
    new_per_day: int | None = None
    sync_interval_minutes: int = 10
    autoplay_audio: bool = True
    tone_colors: bool = True
    mappings: dict = field(default_factory=lambda: mappings.merged(None))


def _url_ok(url: str) -> bool:
    """https anywhere; plain http only for this machine (tests)."""
    from urllib.parse import urlparse
    u = urlparse(url)
    return u.scheme == "https" or (u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost"))


def parse(raw: dict | None) -> tuple[Settings, list[str]]:
    """Settings plus human-readable problems. Bad values fall back to defaults."""
    raw = raw if isinstance(raw, dict) else {}
    s = Settings()
    errors: list[str] = []

    decks = raw.get("decks")
    if isinstance(decks, list):
        for entry in decks:
            if isinstance(entry, str):
                s.decks.append(entry)
            elif isinstance(entry, dict) and isinstance(entry.get("name"), str):
                s.decks.append(entry["name"])
                url, file = entry.get("url"), entry.get("file")
                if isinstance(file, str) and url is None:
                    if file.startswith("/"):
                        s.deck_sources[entry["name"]] = file
                    else:
                        errors.append(f"settings.decks: {entry['name']!r}: file must be an absolute path")
                elif not isinstance(url, str) or file is not None:
                    errors.append(f"settings.decks: {entry['name']!r} needs either a url or a file (or give just the name)")
                elif not _url_ok(url):
                    errors.append(f"settings.decks: {entry['name']!r}: url must start with https://")
                else:
                    s.deck_sources[entry["name"]] = url
            else:
                errors.append(f"settings.decks: {entry!r} is neither a deck name nor {{ name; url | file; }}")
    if not s.decks:
        errors.append("settings.decks must list at least one deck")

    def take(key, attr, ok, what):
        if key in raw and raw[key] is not None:
            if ok(raw[key]):
                setattr(s, attr, raw[key])
            else:
                errors.append(f"settings.{key} must be {what}; using the default")

    is_int = lambda v: isinstance(v, int) and not isinstance(v, bool) and v >= 0
    take("newPerDay", "new_per_day", is_int, "a whole number ≥ 0")
    take("syncIntervalMinutes", "sync_interval_minutes", is_int, "a whole number ≥ 0")
    take("autoplayAudio", "autoplay_audio", lambda v: isinstance(v, bool), "true or false")
    take("toneColors", "tone_colors", lambda v: isinstance(v, bool), "true or false")

    user_maps = raw.get("mappings")
    if user_maps is not None and not isinstance(user_maps, dict):
        errors.append("settings.mappings must be an attribute set; ignoring it")
        user_maps = None
    s.mappings = mappings.merged(user_maps)
    return s, errors
