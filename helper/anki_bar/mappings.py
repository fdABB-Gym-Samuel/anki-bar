"""Which note fields play which role (word, reading, …), per note type."""

ROLES = ["word", "reading", "meaning", "audio",
         "example", "exampleReading", "exampleMeaning", "exampleAudio"]

BUILTIN: dict[str, dict[str, str]] = {
    "HSKStory HSK 1 Recognition v1": {
        "word": "ToneHanzi",
        "wordPlain": "Hanzi",
        "reading": "TonePinyin",
        "meaning": "Meaning",
        "audio": "Audio",
        "example": "ExampleHanzi",
        "exampleReading": "ExamplePinyin",
        "exampleMeaning": "ExampleEnglish",
        "exampleAudio": "StoryTitle",
    },
}


def merged(user: dict | None) -> dict:
    """Built-in mappings with the user's entries replacing them per note type."""
    out = dict(BUILTIN)
    if isinstance(user, dict):
        for name, mapping in user.items():
            if isinstance(mapping, dict):
                out[name] = dict(mapping)
    return out
