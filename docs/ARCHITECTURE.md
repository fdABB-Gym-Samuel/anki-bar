# How anki-bar works

A reference for working on this code. For installing and using it, see the
[README](../README.md); for why it is built this way, see the design doc in
`docs/superpowers/specs/`.

```
 Catppuccin bar (Quickshell)                         anki-bar helper (Python)
 ┌───────────────────────────────┐   JSON lines    ┌──────────────────────────────┐
 │ AnkiPill  AnkiTile  Review-   │  stdin/stdout   │ serve.py   protocol + threads │
 │           │         Window    │ ───────────────▶│ session.py collection, cards  │
 │           └──── Anki (singleton) ◀──────────────│ sync.py    AnkiWeb policy     │
 │ AnkiRoot: IpcHandler "anki"   │   state events  │ decks.py   decks from a link  │
 └───────────────────────────────┘                 │ render.py  fields → display   │
                                                   └──────────────┬───────────────┘
                                                     ~/.local/share/anki-bar/
```

The QML holds no Anki logic. It shows the latest **state** the helper sent and turns clicks
and keys into **requests**. Only the helper touches the collection.

## Repository map

| Path | What |
|---|---|
| `qml/` | The plugin's QML module (`module AnkiBar`). This is what the bar loads. |
| `qml/Anki.qml` | Singleton: starts/restarts the helper, sends requests, holds `state`, `revealed`, `windowOpen`, `hint`; plays audio. |
| `qml/AnkiPill.qml`, `AnkiTile.qml`, `AnkiRoot.qml` | The bar item, dashboard tile and once-per-shell root (review window + IPC). |
| `qml/CardView.qml` | Draws a card (mapped roles, or simplified HTML). Shared by tile and window. |
| `qml/IdleView.qml` | What shows when nothing is due (`idleTile`: stats, a studied word). Loads `idleQml` instead when set, falling back to the built-in view. |
| `qml/ReviewWindow.qml`, `GradeButtons.qml`, `DeckPicker.qml`, `FullSyncPanel.qml` | The review window and its parts. |
| `helper/anki_bar/` | The helper: `__main__` (CLI), `serve`, `session`, `sync`, `auth`, `decks`, `render`, `mappings`, `settings`, `paths`. |
| `helper/tests/` | pytest: unit tests and sync tests against a local `anki.syncserver`. |
| `tests/smoke.sh` | The plugin inside the bar, headless (sway + screenshots + log checks). |
| `bin/anki-bar` | Runs the helper from a checkout (no Nix). |
| `flake.nix` | `packages.default` (plugin, via the bar's `lib.mkPlugin`), `packages.helper`, `apps.default`, checks, devShell. |

## Contract with the bar

The bar (qsbar) loads plugin files by absolute path and gives them properties; see its
README, "Writing a plugin".

| File | Role | Gets |
|---|---|---|
| `AnkiPill.qml` | bar item `anki` | `settings` (required), `pluginId` |
| `AnkiTile.qml` | dashboard tile `anki` | `settings` (required), `pluginId`, `expanded` |
| `AnkiRoot.qml` | root, once per shell | `settings` (required), `pluginId` |

- **Starting the helper:** every component calls `Anki.ensureStarted(settings)`. The first
  call starts the helper; later calls with different settings re-send `configure` (live
  reload of the bar's dev config).
- **Keybind commands** (`IpcHandler { target: "anki" }`, called as
  `catppuccin-bar ipc call anki <fn>`, or `qs -p <bar> ipc call …`): `toggle()`, `open()`,
  `close()`, `sync()`, `reveal()`, `answer(ease: int)`, `lookup(text: string)`,
  `limits(newPerDay: int, reviewsPerDay: int)`, `pickDeck()`.

## The helper

```
anki-bar login [--endpoint URL]   one-time AnkiWeb login; stores only the sync key
anki-bar serve                    the process the bar runs
```

- **Starting it:** the bar runs `anki-bar serve` through `/bin/sh`, so a missing binary is
  an ordinary exit. `ANKI_BAR_HELPER` overrides the command (space-separated).
- **Restarts:** if it exits, the QML marks the state `error` ("helper not running") and
  restarts it after 1, 2, 4 … 60 s.
- **Reloads:** each pill, tile and root `attach()`es to the singleton while it exists. When the
  bar reloads the plugin from a new path (a rebuild, with the bar's live reload), the old
  copy of the singleton has no users left and stops its helper after 1 s. The new helper
  waits up to 15 s (`ANKI_BAR_OPEN_WAIT`) for the collection instead of failing with
  "already open".
- **Logs:** go to stderr, and the bar logs them as `anki-bar helper: …`.

### Protocol

One JSON object per line. The helper writes only protocol lines to its real stdout;
anything else printed (including by Anki) is redirected to stderr.

```
request   {"id": 7, "cmd": "answer", "args": {"cardId": 1700000000, "ease": 3}}
response  {"id": 7, "ok": true, "result": null}
          {"id": 7, "ok": false, "error": "stale card"}
event     {"event": "state", "state": { … }}
```

| cmd | args | result | then |
|---|---|---|---|
| `configure` | the plugin settings | `null` | state; on the first call, the startup sync |
| `setDeck` | `{name}` (any deck in the collection) | `null` | state |
| `answer` | `{cardId, ease}` (ease 1–4 = Again/Hard/Good/Easy) | `null`, or error `"stale card"` if `cardId` is no longer the next card | state |
| `undo` | – | `true` if it undid an answer made here | state |
| `sync` | – | `null` (accepted) | `syncing` state, then the result state |
| `resolveFullSync` | `{direction: "download" \| "upload"}` | `null` (accepted) | as `sync`; rejected unless a full sync is pending |
| `lookup` | `{text, limit?}` | matches: `[{noteId, word, reading, meaning, audio, …}]` (exact word, then words containing the text, then words inside it) | – |
| `setLimits` | `{newPerDay?, reviewsPerDay?}` for the active deck (its own preset) | `null` | state |
| `randomWord` | – | a studied note of the active deck (any note if none studied yet), or `null` for decks without a mapping | – |

- **No state before `configure`:** the helper sends nothing until it has been configured.
- **Bad requests:** an unknown command, bad JSON or an unexpected error gets an `ok: false`
  response. The helper keeps running.

### State

Sent after every change: answers, deck switches, sync start/end, learning cards coming
due, day rollover, a new login.

```jsonc
{
  "status": "ready",          // ready | syncing | offline | loggedOut | error | fullSyncRequired
  "message": "",              // detail for offline/loggedOut/error, deck download problems, media sync
  "lastSync": "2026-12-05T10:00:00+00:00",   // last successful sync, or null
  "decks": ["…"],             // configured decks that exist in the collection
  "missingDecks": ["…"],      // configured but not (yet) in the collection
  "activeDeck": "…",          // or null if no configured deck exists
  "due": {"new": 20, "learning": 0, "review": 0},   // today, with Anki's limits
  "nextDueIn": 3600,          // seconds until something is due (only when card is null)
  "card": null | {…},         // the next card, see below
  "unsyncedReviews": 0,       // reviews not yet sent to AnkiWeb
  "configErrors": ["…"],      // settings/mapping problems (non-fatal)
  "fullSync": null,           // "upload" | "both" while status is fullSyncRequired
  "allDecks": ["…"],          // every deck in the collection (the picker lists them after "decks")
  "limits": {"newPerDay": 20, "reviewsPerDay": 200, "fromNix": false},  // active deck
  "today": {"reviewed": 12, "learned": 48, "dueTomorrow": 9}            // active deck
}
```

**`card`**: always `id`, `mapped` and `intervals` (four labels for the grade buttons).

- **Mapped:**
  - `front` and `back` (role lists);
  - `word`, `reading`, `example` and `exampleReading` as segments `[{text, tone}]` (tone
    0–5);
  - `meaning` and `exampleMeaning` as text;
  - `audio` and `exampleAudio` as absolute file paths.
  - A role is `null` when it isn't shown.
- **Unmapped:**
  - `questionHtml` and `answerHtml` (simplified for Qt rich text);
  - `audioQuestion` and `audioAnswer` (lists of paths).

## Cards (render.py, session.py)

- **Mappings** say which field of a note type plays which **role**: `word reading meaning
  audio example exampleReading exampleMeaning exampleAudio`. `wordPlain` is an alias used
  only to recognise the word on a template.
  - Built-in mappings live in `mappings.py`; the settings' `mappings` override them per
    note type.
  - A note type without its own mapping uses the first mapping whose fields (at least 3)
    it all has (`Session._mapping_for`); that's how HSKStory's HSK 2+ note types are drawn.
  - A mapping naming fields the note type lacks is dropped (`configErrors`), and its cards
    fall back to HTML.
- **Front and back come from the card's own template:**
  - a role whose field is referenced in the front template (`qfmt`) is on the front;
  - the back is the front plus the roles referenced in `afmt`;
  - no mapped role on the front means the card falls back to HTML.
- **Tones:**
  - from `tone-N`/`toneN` span classes when the field has them;
  - otherwise from the pinyin (tone marks or numbers), with characters aligned to
    syllables when the counts match.
  - The QML colours tones only after the reveal.
- **Audio** comes from `[sound:x]`, `<audio src=x>` and `<source src=x>`, resolved in the
  media folder. Missing files are dropped.
- **HTML fallback:**
  - scripts, styles, event attributes and audio are removed;
  - a small set of tags is kept;
  - images get `file://` paths;
  - the answer is cut at Anki's `<hr id=answer>`.

## Data directory

`$ANKI_BAR_DATA`, else `$XDG_DATA_HOME/anki-bar`, else `~/.local/share/anki-bar` (mode 0700):

| File | |
|---|---|
| `collection.anki2`, `collection.media/` | The helper's own collection (Anki's format). |
| `auth.json` | `{"hkey", "endpoint"}`, mode 0600. Never the password. |
| `state.json` | `{"activeDeck"}`, the deck picked in the UI. |
| `decks/*.apkg`, `decks/imported.json` | Downloaded link decks, and the urls/files already imported. |

## Sync policy (sync.py)

Each sync is `sync_collection(auth, sync_media=True)`, then a branch on Anki's `required`:

| Anki says | The helper does |
|---|---|
| no changes / normal sync | done (`ready`) |
| `FULL_DOWNLOAD` (the local collection is empty) | downloads automatically, then re-applies `newPerDay` |
| `FULL_UPLOAD` (AnkiWeb is empty) | `fullSyncRequired`, `fullSync: "upload"`; waits for the user |
| `FULL_SYNC` (both changed incompatibly) | `fullSyncRequired`, `fullSync: "both"`; waits for the user |
| login rejected / no `auth.json` | `loggedOut` |
| network or other sync error | `offline` with the message; retried at the next interval |

- **A user's full-sync choice is re-checked first:** `resolve_full` asks AnkiWeb again and
  only proceeds if the situation is the one the user saw. Otherwise it reports the new
  situation instead.
- **Link and file decks:** after a successful sync, `decks.ensure` imports missing decks given
  as `{ name; url }` (downloaded once, with its own User-Agent since some hosts refuse
  Python's) or `{ name; file }` (an absolute path), never the same source twice, and the
  helper syncs again.
- **`newPerDay`:** each configured deck gets its own options preset, `anki-bar: <deck>`,
  cloned from its current one, with the limit set. It syncs like any option.

### Threads (serve.py)

The collection is locked for the whole of a sync, so syncs run on a worker thread:

- **During a sync:** the main thread queues incoming requests. The worker sends the
  `syncing` state (the last state, with its status changed), syncs, sends the final state,
  then handles the queued requests in order.
- **One lock** guards the whole server. The `syncing` flag is cleared in a `finally`, so an
  error can't leave it stuck.
- **Every 60 s** (`ANKI_BAR_TICK_SECONDS`), `tick()`:
  - re-sends state if the counts, the next card or the day changed;
  - syncs on a new `auth.json` or when the sync interval has passed.

## Testing

```sh
nix develop
pytest helper/tests        # rendering, scheduling, protocol, sync (local anki.syncserver), link decks
nix flake check            # the same, in the Nix sandbox
tests/smoke.sh /tmp/out    # the plugin in the bar, headless: logs checked, screenshots for eyes
```

- **The test deck** (HSKStory HSK 1) is fetched by hash and never committed; set
  `ANKI_BAR_TEST_DECK` to use it outside the dev shell.
- **The smoke test** needs a Wayland-capable machine (it starts a headless sway) and the
  bar's `scripts/smoke.sh`, which it takes from the flake input.

## Changing things

- **A new setting:** add it to `settings.Settings` and `settings.parse` (with an error
  message for bad values), use it in the helper, and document it in the README's table.
  QML gets the raw settings too (`Anki.settings`).
- **A new request:** add `_cmd_<name>(self, args) -> (result, emit_state)` in `serve.Server`,
  a function in `qml/Anki.qml` that `_send`s it, and a test in `test_serve.py`.
- **A new card role:** add it to `mappings.ROLES` and to `Session._card`, then draw it in
  `CardView.qml`.
- **A built-in mapping for another deck:** add it to `mappings.BUILTIN`, and add a test like
  `test_roles_hskstory`.

## Known limitations

- **A `sync` or `resolveFullSync` that arrives during a sync** is acknowledged but not
  repeated afterwards; click again.
- **`configErrors` and partially missing decks** are logged and sent in the state, but not
  shown in the UI yet.
- **While a card is shown,** offline/loggedOut is visible only as the pill's colour.
- **Media-sync errors** are not reported, and a malformed endpoint in `auth.json` shows as
  `error` rather than `loggedOut`.
- **The restart backoff** resets on the first state event, so a helper that crashes right
  after starting retries every second.
