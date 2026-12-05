# anki-bar: Anki reviews in the Catppuccin bar

Status: design, awaiting approval · 2026-11-30

## Why

The owner is learning Mandarin and wants spaced-repetition reviews to come to
them during the day, instead of having to remember to open an app. They use
the Catppuccin Quickshell bar (`~/claude_projects/qsbar`), which now has a
plugin system. This plugin puts Anki reviews into the bar and the dashboard.
It syncs through AnkiWeb, so reviews done here count on their phone and
desktop Anki too, and the other way round.

This is project 2 of 3. Project 1 (the bar's plugin system) is done.
Project 3 (Stylix) is out of scope.

## Goals

- **Pill in the top bar:** the due count for the active deck (e.g. `文 12`)
  and sync status. Clicking it opens the review window.
- **Dashboard tile:** shows the next due card. Click to reveal the answer,
  then click a grade (Again / Hard / Good / Easy). Clicking only; tiles never
  take keyboard focus.
- **Review window:** a focused session, opened from the pill, the tile or a
  compositor keybind. Space/Enter reveals, 1–4 grades, Esc closes, `u`
  undoes the last answer. It has a deck picker.
- **Two-way AnkiWeb sync:** at startup, every `syncIntervalMinutes`, and when
  the review window closes. Offline reviews are kept and sent later.
- **Decks:** the decks are listed in Nix (plugin settings). The active deck is
  chosen in the widget and remembered in `~/.local/share/anki-bar/` (no
  rebuild). It defaults to the first listed deck, and falls back to it when
  the remembered deck is no longer listed.
- **Optional `newPerDay`:** when set, it is written into Anki's options for
  each configured deck, so the phone and desktop follow it too.
- **Field mappings by note type:** say which fields hold the word, reading,
  meaning, audio and example. Mapped cards are drawn by the plugin in the
  bar's theme, with tone-coloured pinyin and characters. A mapping for
  HSKStory's HSK 1 note type ships built in.
- **Fallback for unmapped note types:** the card's own question/answer HTML,
  simplified to what Qt rich text can show (approach A below).
- **Audio:** the word audio plays when the answer is revealed. Example audio
  plays on click. Both can be turned off.
- **Login:** a one-time `anki-bar login` command stores only the AnkiWeb sync
  key, never the password.

## Non-goals

- Adding, editing or deleting notes. Deck management beyond picking from the
  configured list. Statistics.
- Typing answers, handwriting, or cloze-specific UI (cloze cards fall back
  to HTML).
- Showing cards exactly as Anki does (would need QtWebEngine, which
  Quickshell isn't built with).
- Multiple Anki profiles or accounts.
- Installing fonts (the README says what to install).

## Anti-goals (a failure even if it works)

- **Losing reviews or overwriting AnkiWeb without being asked.** The plugin
  never does a full upload on its own, and never a full download that would
  throw away unsynced local reviews.
- **Storing the AnkiWeb password,** or putting any secret in Nix or the Nix
  store.
- **The bar freezing or breaking because of Anki.** All Anki work happens in a
  separate helper process. If it crashes, the pill shows an error and the
  helper restarts with backoff.
- **Grabbing the keyboard** anywhere except the open review window.

## Constraints

- **Plugin contract** (qsbar README, "Writing a plugin"):
  - built with `catppuccin-bar.lib.mkPlugin`;
  - `settings` and `pluginId` are given at creation; `screen` and `expanded`
    are bound right after;
  - the root object is created once per shell;
  - shared state lives in a singleton of the plugin's QML module;
  - `runtimeInputs` adds programs to the bar's PATH.
- **Anki's Python library** comes from nixpkgs' `anki` package (25.09.x): the
  `anki.lib` output plus `anki.dependencies`. Verified that it opens a
  collection and has `sync_login`, `sync_collection`, `sync_media`, the v3
  scheduler (`get_queued_cards`, `answer_card`, `describe_next_states`) and
  `anki.syncserver`.
- **Quickshell 0.3** on Hyprland, Wayland.
- **The HSKStory HSK 1 deck (HSK 3.0, 2026)** is the reference deck:
  - download: `https://audio.hskstory.com/downloads/anki/hskstory-hsk1-anki-v11.apkg`
  - hash: `sha256-N0qRlQZXlrBSka9PYodijbMkKwyTl13tOcf5jveZa60=`
  - licence: CC BY-SA 4.0
  - deck name: `HSK 3.0 (2026) – HSK 1 Vocabulary · HSKStory`
  - note type: `HSKStory HSK 1 Recognition v1`, with fields
    `Hanzi, ToneHanzi, TonePinyin, Meaning, Audio, ExampleHanzi,
    ExamplePinyin, ExampleEnglish, StoryURL, StoryTitle`
  - `ToneHanzi`/`TonePinyin` wrap each syllable in `<span class="tone tone-N">`.
  - Audio is in HTML `<audio class="word-audio" src="…mp3">` (in `Audio`) and
    `<audio class="example-audio" src="…">` (in `StoryTitle`), not
    `[sound:…]`.
  - All 300 notes have both audio files.
  - It isn't committed to the repo: tests fetch it with `fetchurl`.

## Approaches considered

How the widget talks to Anki:

1. **One long-running helper speaking JSON lines over stdin/stdout (chosen by
   the owner).** It keeps the collection open, so responses are instant. It
   is the only thing that ever touches the collection file, and it syncs in
   the background.
2. **A command per action** (`anki-bar next`, `anki-bar answer 3`). Rejected:
   every click reopens the collection, and concurrent invocations fight over
   Anki's file lock.
3. **A local socket server.** Rejected: there's only one client, so it adds
   moving parts for nothing.

Fallback for note types without a mapping (owner chose A):

- **A. Simplified HTML in Qt rich text (chosen).**
- B. A separate window rendering with Anki's own web view: heavy, ignores the
  theme, and can't be used in the tile.
- C. Patching Quickshell to enable QtWebEngine: maintenance burden.

## Design

### Repo layout

```
flake.nix               package (mkPlugin), helper package, checks, devShell
helper/anki_bar/        Python package: serve, login, protocol, render, tones, sync policy
helper/tests/           pytest
qml/                    the plugin's QML module (qmldir: module AnkiBar)
  qmldir
  Anki.qml              singleton: talks to the helper, holds state
  AnkiPill.qml          bar item
  AnkiTile.qml          dashboard tile
  AnkiRoot.qml          root: review window + IpcHandler
  ReviewWindow.qml
  CardView.qml          draws a card (mapped or HTML fallback); shared by tile and window
  DeckPicker.qml
docs/
```

The flake takes `catppuccin-bar` (qsbar) as an input, for `lib.mkPlugin` and
for its smoke-test scripts.

### Settings (from Home Manager, via the bar)

```nix
programs.catppuccinBar.plugins = [{
  package = inputs.anki-bar.packages.${system}.default;
  settings = {
    decks = [ "HSK 3.0 (2026) – HSK 1 Vocabulary · HSKStory" ];  # required, ≥ 1
    newPerDay = 20;              # optional; null/absent = leave Anki's setting alone
    syncIntervalMinutes = 10;    # default 10; 0 = only at start and on window close
    autoplayAudio = true;        # default true
    toneColors = true;           # default true
    mappings = {                 # optional; merged over the built-in mappings
      "Some Note Type" = {
        word = "Hanzi"; reading = "Pinyin"; meaning = "English";
        audio = "Sound";                         # optional
        example = "Sentence";                    # optional
        exampleReading = "SentencePinyin";       # optional
        exampleMeaning = "SentenceEnglish";      # optional
        exampleAudio = "SentenceSound";          # optional
      };
    };
  };
}];
bar.right = [ … "anki" ];
dashboard.tiles = [ … { id = "anki"; col = …; row = …; w = …; h = …; } ];
```

The built-in mapping for `HSKStory HSK 1 Recognition v1` is:

```
word = "ToneHanzi"; wordPlain = "Hanzi"; reading = "TonePinyin"; meaning = "Meaning";
audio = "Audio"; example = "ExampleHanzi"; exampleReading = "ExamplePinyin";
exampleMeaning = "ExampleEnglish"; exampleAudio = "StoryTitle";
```

The helper validates the settings. Problems (unknown deck, mapping naming a
missing field) are reported in its state and logged. They aren't fatal: an
unknown deck is skipped, and a bad mapping falls back to HTML.

**Front and back follow the deck (owner's choice).** A mapping says how to
style fields (which is the word, the reading, and so on). It doesn't say
where they go. For each card, the helper reads the card's own template:

- A mapped field referenced in the template's front (`qfmt`, `{{Field}}`,
  `{{#Field}}` or `{{^Field}}`, filters like `{{text:Field}}` included) goes
  on the front.
- Mapped fields referenced only in the back (`afmt`) go on the back, along
  with the front ones.
- Mapped fields referenced in neither template aren't shown.
- So HSKStory's front is only the plain characters (`Hanzi`). A reverse
  template (meaning → word) automatically gets the meaning on the front.
- When the front uses the word only through a different field than the
  mapping's `word` (HSKStory's front uses `Hanzi`, the mapping styles
  `ToneHanzi`), the helper treats them as the same role. The built-in
  HSKStory mapping lists `wordPlain = "Hanzi"` as an alias.
- **Tone colours are only shown after the reveal.** Coloured characters on
  the front would give the tones away.
- **Audio** autoplays when the card side it's on is shown, which for
  HSKStory means on reveal.
- A card whose template references no mapped field on the front falls back
  to HTML.

### Data directory

`$XDG_DATA_HOME/anki-bar/` (default `~/.local/share/anki-bar/`). The env var
`ANKI_BAR_DATA` overrides it, for tests. It holds:

- `collection.anki2` and `collection.media/` (Anki's own layout);
- `auth.json` (`{ "hkey": …, "endpoint": … }`, mode 0600);
- `state.json` (`{ "activeDeck": … }`).

### Helper (Python)

Entry point `anki-bar`, a wrapper with the right PYTHONPATH:

- **`anki-bar login [--endpoint URL]`:** prompts for the email and password,
  and calls `sync_login` on a bare Anki backend (`RustBackend`, no collection
  opened), so it works while the bar and `serve` are running. It writes
  `auth.json` (mode 0600); the password is never written. `--endpoint` is
  for tests and self-hosted sync servers. A running `serve` re-reads
  `auth.json` before every sync and checks its modification time once a
  minute; a new key triggers a sync, so `loggedOut` clears on its own.
- **`anki-bar serve`:** the long-running process. It reads JSON requests line
  by line from stdin and writes JSON responses and events to stdout. Logs go
  to stderr.

**Protocol** (one JSON object per line):

- Request: `{"id": n, "cmd": "...", "args": {...}}`.
- Response: `{"id": n, "ok": true, "result": …}` or
  `{"id": n, "ok": false, "error": "..."}`.
- Event (unsolicited): `{"event": "state", "state": {...}}`. It is sent after
  any change: startup, sync start/end, answer, deck change, day rollover.

Commands:

| cmd | args | effect |
|---|---|---|
| `configure` | the plugin `settings` | Validate. Apply `newPerDay` (see below). Pick the active deck. Start the sync timer. Emits state. First command QML sends. |
| `setDeck` | `{name}` | Must be one of the configured decks. Persist to `state.json`. Emits state. |
| `answer` | `{cardId, ease}` (1–4) | Answer the current card if `cardId` matches (else error: stale). Emits state with the next card. |
| `undo` | — | Undo the last answer if Anki's undo allows it. Emits state. |
| `sync` | — | Sync now (no-op if one is running). |
| `resolveFullSync` | `{direction: "download" \| "upload"}` | Only valid while state says `fullSyncRequired`; see the sync policy. |

**State** (what the QML shows):

```json
{
  "status": "ready|syncing|offline|loggedOut|error|fullSyncRequired",
  "message": "human-readable detail for errors/offline",
  "lastSync": "ISO time or null",
  "decks": ["…configured, existing decks…"],
  "missingDecks": ["…configured but not in the collection…"],
  "activeDeck": "…",
  "due": {"new": 5, "learning": 2, "review": 12},
  "nextDueIn": 3600,              // seconds until something is due, when none are now
  "card": null | {
    "id": 123, "mapped": true,
    "front": ["word"],                       // roles on the front (from the template)
    "back": ["word", "reading", "meaning", "audio", "example", …],  // roles shown after reveal
    "word": [{"text": "你", "tone": 3}, …],   // tone 0 = unknown/neutral-less
    "reading": [{"text": "nǐ", "tone": 3}, …],
    "meaning": "you",
    "audio": "/abs/path.mp3" | null,
    "example": [...segments...] | null, "exampleReading": [...] | null,
    "exampleMeaning": "…" | null, "exampleAudio": "/abs/path.mp3" | null,
    // unmapped:
    "questionHtml": "…", "answerHtml": "…", "audioQuestion": [...], "audioAnswer": [...],
    "intervals": ["<1m", "6m", "1d", "3d"]   // label under each grade button
  },
  "unsyncedReviews": 3,
  "configErrors": ["…"]
}
```

- **Due counts:** `due` is today's counts for the active deck, as Anki
  computes them (with daily limits applied). The pill shows the sum.
- **Next card:** `card` is the top of the scheduler queue for the active deck
  (`get_queued_cards`). The helper selects the deck as Anki's current deck
  before asking.
- **Day rollover:** the helper checks once a minute (Anki's day boundary) and
  emits fresh state when the day changes.

**Rendering mapped cards** (`render.py`):

- Text fields are HTML-stripped to plain text.
- `word`, `reading` and `example*` become segments with tones:
  - **If the field has tone markup** (`class="… tone-N …"` or `toneN`), use
    it.
  - **Else for the reading:** derive the tone per syllable from the pinyin
    tone marks or tone numbers.
  - **Else for the characters:** align them one to one with the reading's
    syllables when the counts match; otherwise tone 0.
- **Audio** is taken from `[sound:x]`, `<audio src=x>` or `<source src=x>`,
  resolved to an absolute path in the media folder, and dropped if the file
  doesn't exist.

**Rendering unmapped cards (approach A):** `card.question()` and
`card.answer()` HTML is simplified:

- remove `<script>`, `<style>` and event attributes;
- remove audio tags (collected into the audio lists);
- keep b/i/u/br/p/div/span/font/img/table/ruby;
- rewrite `img src` to absolute `file://` paths;
- drop the question part from the answer when Anki's `<hr id=answer>` marker
  is present.

QML shows it with `Text.RichText` in the theme's text colour.

**`newPerDay`:** for each configured deck that exists, the helper makes sure
the deck uses an options preset named `anki-bar: <deck name>`. It creates the
preset by cloning the deck's current preset, so all other options are kept.
It then sets `new.perDay` and saves. That's a normal synced change, so other
devices follow. If `newPerDay` is absent, nothing is touched.

**Sync policy** (`sync.py`):

- **Every sync:** `sync_collection(auth, sync_media=True)`. Media sync then
  runs on Anki's own background thread. Its errors surface later through
  `media_sync_status()`, which the helper polls and reports in `message`.
- **Branch on Anki's answer, not on our own guesses:** the response's
  `required` field says what's needed.
  - `NO_CHANGES` / `NORMAL_SYNC`: done.
  - `FULL_DOWNLOAD` (Anki says the local side is empty, e.g. first run):
    download automatically.
  - `FULL_UPLOAD` (AnkiWeb is empty, local isn't): status
    `fullSyncRequired`, offering only Upload ("AnkiWeb is empty; upload this
    collection?").
  - `FULL_SYNC` (both sides changed in ways that can't merge): status
    `fullSyncRequired`, with `unsyncedReviews` and both buttons, each saying
    what it loses. Nothing happens until the user picks.
- **Full sync mechanics:** `close_for_full_sync()`, then
  `full_upload_or_download(auth=…, server_usn=…, upload=…)`, then
  `reopen(after_full_sync=True)`. After a download, `newPerDay` is applied
  again, because the download replaces the local deck options.
- **No auth:** status `loggedOut`; reviews keep working locally.
- **Network error:** status `offline`, message set; retry at the next
  interval.
- **Auth rejected:** status `loggedOut`, message "run `anki-bar login`".
- **Endpoint:** `SyncCollectionResponse.new_endpoint`, when set, is saved
  into `auth.json` and used from then on, as Anki does.
- **While syncing:** Anki locks the collection for the whole sync, so the
  helper runs a sync as one step. Requests that arrive meanwhile wait in
  order and are answered after it. State says `status: "syncing"`, and the
  QML disables the grade buttons and shows the spinner, so you can't grade
  into a queue by accident. Sync calls use Anki's own network timeouts; a
  stuck sync ends as `offline`.

**Missing decks:** a configured deck that isn't in the collection is listed
in `missingDecks`. The tile and window show "Import *name* in Anki and sync"
(the plugin doesn't import decks). The README says to import the deck once
in desktop Anki or AnkiDroid/AnkiMobile and sync.

**Robustness:**

- The helper never exits on a bad request; it answers with an error.
- If it does exit, the QML singleton restarts it with backoff (1s, 2s, 4s …
  capped at 60s) and shows status `error` meanwhile.
- The collection is closed cleanly on SIGTERM/EOF.

### QML

- **`Anki` (singleton):**
  - **Runs the helper:** a Quickshell `Process` with
    `command: ["anki-bar", "serve"]`, `stdinEnabled`, and a `SplitParser` on
    stdout.
  - **Starts sending once settings arrive:** the singleton can't receive
    contract properties itself. Each plugin component calls
    `Anki.ensureStarted(settings)` from `Component.onCompleted`. The first
    call starts the helper and sends `configure`; later calls with different
    settings (dev-config hot reload) send `configure` again.
  - **Exposes** `state`, `revealed` (bool, shared so the tile and window agree)
    and `windowOpen`.
  - **Functions:** `reveal()`, `answer(ease)`, `undo()`, `setDeck(name)`,
    `sync()`, `resolveFullSync(dir)`, `playAudio(path)`.
- **Playing audio:** `playAudio` runs `pw-play <file>` (PipeWire), with `mpv
  --no-video` as a fallback, through `Process`. The plugin's `runtimeInputs`
  include `pipewire` (and `mpv` only if `pw-play` can't decode mp3; the
  builder verifies this).
- **`AnkiPill`:**
  - icon `文` plus the due sum;
  - accent colour by status: syncing shows a spinner, offline/loggedOut is
    dimmed, error and fullSyncRequired are red;
  - hidden only if `settings.decks` is empty;
  - click toggles the review window.
- **`AnkiTile`:**
  - **header:** deck name (elided) plus the due counts in Anki's colours (new
    blue, learning red, review green, mapped to Theme accents);
  - **body:** `CardView` (front; after reveal, the answer);
  - **footer:** after reveal, four grade buttons with interval labels;
  - **nothing due:** "Done for now · next in 2h".
  - **Problems:** a status message replaces the card when the helper is down,
    logged out with no cards, and so on.
- **`CardView`:**
  - **Mapped:** shows the roles in `card.front`, and after the reveal those in
    `card.back`: big word, reading under it, meaning, example block (example
    sentence, its pinyin and translation, ▶ for example audio). Tone colours
    apply only after the reveal. It scales the word with
    `fontSizeMode: Text.Fit` to the space available.
  - **Unmapped:** RichText.
  - **Tone colours** (when `toneColors`): 1 red, 2 peach, 3 green, 4 blue,
    neutral/0 subtext. Catppuccin accents from `Theme`.
  - **Fonts:** the word uses `"Noto Sans CJK SC"` falling back to
    `Theme.font`. The README recommends `noto-fonts-cjk-sans`.
- **`ReviewWindow`** (in `AnkiRoot`):
  - **Window:** a layer-shell overlay `PanelWindow` on the focused monitor
    (`Hyprland.focusedMonitor`), centered, about 560×440, with
    `WlrLayershell.keyboardFocus: Exclusive` while open.
  - **Keys:** Space/Enter reveal; 1–4 grade (only when revealed); `u` undo;
    `d` cycles the deck; Esc or clicking outside closes.
  - **Contents:** a deck picker in the header, sync status, and the
    full-sync-required panel with the two buttons when needed.
  - **Closing** triggers a sync.
- **`AnkiRoot`:** creates the window and
  `IpcHandler { target: "anki" }` with `toggle()`, `open()`, `close()` and
  `sync()`. The README shows binding it in Hyprland:
  `bind = SUPER, A, exec, catppuccin-bar ipc call anki toggle`.

### Testing

- **pytest** (helper, in `nix flake check`):
  - Uses a temp data dir with the HSKStory deck imported (fixture via
    `fetchurl`), and the protocol tested in-process and through a real
    `serve` subprocess.
  - **Scheduling:** `configure` → state with due counts → `answer` → next
    card; `undo` restores; a stale `cardId` is rejected; `setDeck` persists
    and falls back when the deck isn't configured.
  - **Rendering:** front/back roles follow the template (HSKStory front is
    the word only; a reverse template puts the meaning on the front; a
    template with no mapped front field falls back to HTML); the HSKStory
    mapping gives tones from its spans; derived
    tones from plain pinyin (`nǐ hǎo`, `ni3 hao3`, neutral `ma`);
    alignment of characters to the reading; audio extraction from all three
    syntaxes, with missing files dropped; unmapped HTML simplification
    (script and onclick removed, img rewritten, answer split at the `hr#answer`
    marker).
  - **`newPerDay`:** creates `anki-bar: <deck>` cloned from the old preset
    (other options equal), sets the limit, and is idempotent. Absent means
    untouched.
  - **Sync,** against a local `anki.syncserver` (started by the test with
    `SYNC_USER1`):
    - **first run:** an empty local collection downloads automatically;
    - **normal two-way:** reviews on "another device" (a second collection
      synced to the same server) show up, and the other way round;
    - **conflict:** a forced full sync with local reviews gives
      `fullSyncRequired` and doesn't download until `resolveFullSync`;
    - **empty server:** a non-empty local collection against a fresh server
      gives `fullSyncRequired` offering only upload;
    - **during a sync:** an `answer` sent mid-sync is answered after it, in
      order;
    - **login:** `anki-bar login --endpoint` against the local server writes
      `auth.json` without opening the collection, and a running `serve` picks
      it up and syncs;
    - **after a full download:** `newPerDay` is applied again;
    - **errors:** wrong credentials give `loggedOut`; server down gives
      `offline`.
- **Headless smoke** (qsbar's `scripts/smoke.sh`, from the input): the bar
  runs with this plugin, a data dir pre-seeded with the deck (no auth, so
  status `loggedOut`), and the pill and tile placed.
  - Log assertions: helper started, state received.
  - Screenshots checked by eye: the pill shows the due count; the tile shows
    a tone-coloured card; after `IPC="anki open"` the window shows. The
    smoke `HOOK` runs a reveal/answer through IPC, and the due count drops.
- **Manual (owner):** `anki-bar login`, the real sync with their AnkiWeb
  account, audio playback, and the keybind.

## Left to the builder

- Exact visual layout of the tile, window and pill within the description
  above.
- Internal module structure of the helper.
- Whether `pw-play` handles mp3 (else add `mpv`).
- How day rollover is detected (`col.sched.day_cutoff` or similar).
- How the smoke test drives reveal/answer (extra IPC functions are fine, e.g.
  `reveal()` and `answer(n)` on the `anki` target).

## Addendum (2026-12-05): decks from a link (owner's request)

A `decks` entry may be a name (as before) or `{ name = "…"; url = "https://…/deck.apkg"; }`.

- **When:** after a successful sync (so a fresh install first gets the user's AnkiWeb
  collection, and importing never causes a one-way-sync conflict).
- **Download:** if the deck named `name` isn't in the collection and this `url` hasn't been
  imported before, the helper downloads it once to `<data dir>/decks/` (kept permanently).
- **Import:** it imports the file with Anki's own importer, with the deck's own scheduling
  left out, records the url in `<data dir>/decks/imported.json`, then syncs again so
  AnkiWeb and other devices get the deck.
- **Never twice:** a url that was imported once is never imported again, even if the deck
  is later deleted.
- **Problems** (download fails, or the file has no deck called `name`) appear in the state
  `message` and are retried at the next sync. They're never fatal.
- **Logged out:** nothing is downloaded; the hint says to log in first.
- `http://` is accepted only for localhost (tests); otherwise `https://` is required.
