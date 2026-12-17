# anki-bar

Anki reviews in the [Catppuccin Quickshell bar](https://github.com/fdABB-Gym-Samuel/qsbar),
built for learning Mandarin but usable with any deck.

- **Pill** in the top bar: `文 12`, the cards due today in the active deck. Its colour shows
  the sync status. Click it to open the review window.
- **Dashboard tile**: the next card. Click it to reveal the answer, then click
  Again / Hard / Good / Easy.
- **Review window**: a focused session. It opens from the pill or a keybind.
  - Keys: <kbd>Space</kbd> reveals, <kbd>1</kbd>–<kbd>4</kbd> grade, <kbd>U</kbd> undoes,
    <kbd>D</kbd> opens the deck picker (↑/↓, Enter), <kbd>R</kbd> syncs now, <kbd>Esc</kbd> closes,
    <kbd>M</kbd> switches to the card's pictures and videos (←/→ for the next one).
  - **Deck picker:** your configured decks first, then every other deck in your collection.
  - **↻** syncs now (otherwise it syncs every 10 minutes, at startup and when the window closes).
  - **⚙** sets this deck's new cards/day and reviews/day. They're saved in the deck's Anki
    options, so your phone follows.
  - **▶** plays the word, and the example sentence's own ▶ plays the sentence.
  - **Media tab:** after the reveal, a card with pictures or videos on its back gets
    "Card · Media" at the top. Media shows them one at a time, fitted to the window; a video
    plays there (click to pause or play it again). Videos need Qt Multimedia, which the bar
    adds for this plugin; without it you see the video's still.
  - **Look words up:** select text in the example sentence or meaning, and a popup lists the
    matching words from your decks (the exact word, words containing it, and the words inside
    it) with reading, meaning and ▶. "copy" puts the selection on the clipboard. It works for
    any deck with a field mapping.
- **Two-way AnkiWeb sync**: reviews done here count on your phone and in desktop Anki, and
  the other way round. Syncs happen at startup, every 10 minutes and when the review
  window closes. Reviews made offline are kept and sent later.
- **Cards follow each deck's own design**: what's on the front and the back comes from the
  card's template. Mapped decks are drawn in the bar's theme, with **tone-coloured** pinyin
  and characters, which only appear after the reveal so they don't give the tones away.
  Other decks show a simplified version of Anki's own card.

The bar talks to a small Python helper (`anki-bar serve`) that uses Anki's own library and
keeps its own copy of your collection, so it never touches desktop Anki's files.

## Install

In your flake:

```nix
inputs.anki-bar = {
  url = "git+ssh://git@github.com/fdABB-Gym-Samuel/anki-bar";   # wherever you push it
  inputs.catppuccin-bar.follows = "quickshell-bar";
};
```

In home-manager, next to the bar:

```nix
{ inputs, pkgs, ... }:
let system = pkgs.stdenv.hostPlatform.system; in
{
  programs.catppuccinBar = {
    plugins = [{
      package = inputs.anki-bar.packages.${system}.default;
      settings = {
        decks = [{
          name = "HSK 3.0 (2026) – HSK 1 Vocabulary · HSKStory";
          url = "https://audio.hskstory.com/downloads/anki/hskstory-hsk1-anki-v11.apkg";
        }];
        newPerDay = 20;
      };
    }];
    bar.right = [ "cpu" "memory" "network" "bluetooth" "volume" "battery" "anki" ];
    dashboard.tiles = [ /* …your tiles…, */ { id = "anki"; col = 0; row = 0; w = 8; h = 4; } ];
  };

  # For `anki-bar login`, and a font with Chinese characters:
  home.packages = [ inputs.anki-bar.packages.${system}.helper pkgs.noto-fonts-cjk-sans ];

  # Keybind for the review window (Hyprland):
  wayland.windowManager.hyprland.settings.bind = [
    "SUPER, A, exec, catppuccin-bar ipc call anki toggle"
  ];
}
```

The other keybind commands are `open`, `close`, `sync`, `reveal`, `media` and `answer <1-4>`, all
called as `catppuccin-bar ipc call anki <command>`.

## Install without Nix

You need [Quickshell](https://quickshell.outfoxxed.me) 0.3+, the Catppuccin bar checked out
somewhere, Python 3.12+ and Anki's Python library 25.09 or newer.

1. **The helper.** Install Anki's library (`pip install --user anki`) and clone this repo.
   `bin/anki-bar` runs the helper from the checkout. Put it on your `PATH` (e.g.
   `ln -s ~/src/anki-bar/bin/anki-bar ~/.local/bin/`), or set `ANKI_BAR_HELPER="/path/to/anki-bar serve"`
   for the bar. If `python3` isn't the Python that has `anki`, set `ANKI_BAR_PYTHON`.
   Check it with `anki-bar login --help`.
2. **The plugin in the bar.** The bar reads its layout from the JSON file named by
   `CATPPUCCIN_BAR_CONFIG`, or from `dev-config.json` next to its `shell.qml`. Add the plugin
   there with absolute paths to this repo's `qml/` files:

   ```json
   {
     "bar": { "right": ["cpu", "memory", "network", "volume", "battery", "anki"] },
     "dashboard": { "tiles": [ { "id": "anki", "col": 0, "row": 0, "w": 8, "h": 4 } ] },
     "plugins": [{
       "id": "anki",
       "barItems": { "default": "/home/you/src/anki-bar/qml/AnkiPill.qml" },
       "tiles":    { "default": "/home/you/src/anki-bar/qml/AnkiTile.qml" },
       "root": "/home/you/src/anki-bar/qml/AnkiRoot.qml",
       "settings": {
         "decks": [{ "name": "HSK 3.0 (2026) – HSK 1 Vocabulary · HSKStory",
                     "url": "https://audio.hskstory.com/downloads/anki/hskstory-hsk1-anki-v11.apkg" }]
       }
     }]
   }
   ```

   A `dashboard.tiles` list replaces the default tiles, so list all of them; see the bar's
   `defaults.json`. Without Nix nothing checks this file, so overlapping tiles or wrong
   names are only logged.
3. **Run the bar** with its module on the import path:
   `QML_IMPORT_PATH=/path/to/qsbar qs -p /path/to/qsbar`. Plugin audio uses `pw-play`
   (PipeWire); `mpv` works as a fallback. Install a CJK font such as Noto Sans CJK.

## First-time setup

1. **Decks:** give a deck as `{ name; url; }` (as above) and the plugin downloads it once to
   `~/.local/share/anki-bar/decks/`, imports it after your first sync and syncs it to AnkiWeb,
   so your phone gets it too. Or give a file you have: `{ name; file = ./decks/hsk1.apkg; }`, or
   let Nix download it with a pinned hash: `file = pkgs.fetchurl { url = "…"; hash = "sha256-…"; };`.
   A link or file is never imported twice, even if you later delete the deck. `name` must be
   the deck's name inside the file.
   A plain name means a deck you already have; import those once in Anki and sync. For
   Mandarin, the [HSKStory HSK 1 deck](https://hskstory.com/anki/hsk-1) (HSK 3.0, 2026 list,
   with word and sentence audio) works out of the box.
2. **Log in once:** `anki-bar login` (or `nix run <this flake> -- login`). It asks for your
   AnkiWeb email and password and stores **only the sync key AnkiWeb returns**, never your
   password, in `~/.local/share/anki-bar/auth.json` (mode 0600). This works while the bar
   is running: the helper picks up the key within a minute and syncs.

The first sync downloads your collection. Until you log in, everything works offline and
the pill is dimmed.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `decks` | (required) | Decks to study: a name, or `{ name; url; }` (https) or `{ name; file; }` (absolute path, e.g. a Nix path or `fetchurl`) to have it imported. Pick the active one in the window; the choice is remembered without a rebuild. |
| `newPerDay` | unset | New cards per day. When set, each listed deck gets its own options preset `anki-bar: <deck>` with this limit, which syncs, so your phone follows it too. When unset, Anki's own setting applies. |
| `syncIntervalMinutes` | `10` | How often to sync; `0` means only at startup and when the window closes. |
| `autoplayAudio` | `true` | Play the word's audio when the answer is revealed (and front audio when a card appears in the window). |
| `toneColors` | `true` | Colour pinyin and characters by tone after the reveal: 1 red, 2 peach, 3 green, 4 blue. |
| `textScale` | `1.25` | Text size in the review window (1.0 = the smaller original size). |
| `hideExampleReading` | `true` | Hide the example sentence's reading (pinyin) until you click the example. |
| `hideExampleMeaning` | `true` | Hide the example sentence's translation too; one click on the example shows both. |
| `idleTile` | `[ "stats" "word" ]` | What the tile and window show when nothing is due, in order: `"stats"` (reviewed today, learned, due tomorrow) and `"word"` (a word you've studied; click for another). `[ ]` leaves only the "Done for now" line. |
| `idleQml` | unset | Your own QML file for that space instead (see below). |
| `pillIcon` | `"文"` | The text/glyph before the count in the top bar (e.g. a Nerd Font icon). |
| `mappings` | built-in | Which fields of a note type are the word, reading and so on (see below). |

Problems with the settings (an unknown deck, a mapping naming a missing field) are logged by
the bar (`anki-bar helper: …`) and never fatal.

### Your own idle view (`idleQml`)

When nothing is due, the tile and window can show your own QML instead of the built-in
view. Keep the file and anything it uses (images) in one folder, and point at the file through
the folder so relative paths work:

```nix
settings.idleQml = "${./anki-idle}/Idle.qml";   # ./anki-idle/ holds Idle.qml and bg.png
```

```qml
// anki-idle/Idle.qml
import QtQuick
import CatppuccinBar   // Theme: the bar's colours and font
import AnkiBar         // Anki: what the plugin knows

Item {
    Image { anchors.fill: parent; source: "bg.png"; fillMode: Image.PreserveAspectCrop; opacity: 0.4 }
    Text {
        anchors.centerIn: parent
        text: Anki.nextDueText            // "15h", "25m", "2d"
        color: Theme.peach
        font.pixelSize: 64
        font.bold: true
    }
}
```

What you can use from `Anki`:

| Name | What |
|---|---|
| `Anki.nextDueText` | time until something is due, e.g. `"15h"` |
| `Anki.hint` | the built-in line, e.g. "Done for now · next in 15h" or a login/offline message |
| `Anki.state` | everything the helper reports (`due`, `today.reviewed/learned/dueTomorrow`, `activeDeck`, `status`, …; see docs/ARCHITECTURE.md) |
| `Anki.idleWord`, `Anki.fetchIdleWord()` | a studied word (`word`/`reading` as `[{text, tone}]`, `meaning`, `audio`), and a new one |
| `Anki.playAudio(path)`, `Anki.sync()`, `Anki.windowOpen` | actions |

Your item may declare `property var settings` and `property real textScale` to receive the
plugin settings and the text size. If the file fails to load, the error is logged and the
built-in view is shown.

### Field mappings

A mapping tells the plugin how to style a note type's fields. Where each field goes (front
or back) still comes from the card's own template. Built in:

```nix
mappings."HSKStory HSK 1 Recognition v1" = {
  word = "ToneHanzi"; wordPlain = "Hanzi";   # wordPlain: the same word without tone markup
  reading = "TonePinyin"; meaning = "Meaning"; audio = "Audio";
  example = "ExampleHanzi"; exampleReading = "ExamplePinyin";
  exampleMeaning = "ExampleEnglish"; exampleAudio = "StoryTitle";
};
mappings."wordfinch" = {             # cards from the Wordfinch browser extension
  word = "Word"; reading = "Reading"; meaning = "Meaning";
  example = "Sentence"; exampleReading = "SentenceReading";
  exampleMeaning = "SentenceTranslation"; exampleAudio = "Audio";   # Audio: the sentence's recording
};
```

A mapping also applies to any note type that has **all** the fields it names (at least 3), so
HSKStory's HSK 2, HSK 3, … decks use the built-in HSK 1 mapping without new entries.
Cards with no mapping show their own HTML, simplified: the front large, images capped to 160 px
high.

For your own note types, give at least the fields its front uses. Every role is optional:
`word reading meaning audio example exampleReading exampleMeaning exampleAudio`.

- **Tones** come from `tone-N` / `toneN` span classes if the field has them. Otherwise
  they're worked out from the pinyin (tone marks or numbers) and matched to the characters.
- **Audio** may be `[sound:…]` or `<audio src=…>`. Anki's text-to-speech tags
  (`[anki:tts …]…[/anki:tts]`) aren't shown.
- **Pictures and videos** (`<img>`, `<video src poster>`) on the back go to the Media tab,
  mapped or not. Images named `_…` belong to the template (a deck's logo) and are left out.

## Sync, and what is never done without asking

Normal syncs merge both ways. Sometimes Anki needs a one-way sync, e.g. after a note type was
edited on two devices, or when AnkiWeb is empty. The plugin then **does nothing until you
choose** in the review window: download (replaces this copy; the panel says how many local
reviews that loses) or upload (replaces AnkiWeb's). The one exception: a brand-new, empty
local copy downloads automatically.

Data lives in `~/.local/share/anki-bar/` (override with `ANKI_BAR_DATA`):

- `collection.anki2` and its media;
- `auth.json` (the sync key);
- `state.json` (the active deck).

## Development

For how it works inside (protocol, state, sync rules, where to change what), see
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

```sh
nix develop
pytest helper/tests          # helper: rendering, scheduling, sync against a local Anki sync server
nix flake check              # the same, in the sandbox
tests/smoke.sh /tmp/smoke    # the plugin inside the bar, headless (screenshots + log checks)
```

The tests use the HSKStory deck, fetched by hash. It is not stored in this repo.
