"""The plugin settings from home-manager, parsed and checked."""

from dataclasses import dataclass, field

from . import mappings


@dataclass
class Settings:
    decks: list[str] = field(default_factory=list)
    new_per_day: int | None = None
    sync_interval_minutes: int = 10
    autoplay_audio: bool = True
    tone_colors: bool = True
    mappings: dict = field(default_factory=lambda: mappings.merged(None))


def parse(raw: dict | None) -> tuple[Settings, list[str]]:
    """Settings plus human-readable problems. Bad values fall back to defaults."""
    raw = raw if isinstance(raw, dict) else {}
    s = Settings()
    errors: list[str] = []

    decks = raw.get("decks")
    if isinstance(decks, list) and decks and all(isinstance(d, str) for d in decks):
        s.decks = list(decks)
    else:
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
