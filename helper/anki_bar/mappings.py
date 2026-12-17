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
    # Wordfinch (the browser extension): the line's recording is the example's audio
    "wordfinch": {
        "word": "Word",
        "reading": "Reading",
        "meaning": "Meaning",
        "example": "Sentence",
        "exampleReading": "SentenceReading",
        "exampleMeaning": "SentenceTranslation",
        "exampleAudio": "Audio",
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
