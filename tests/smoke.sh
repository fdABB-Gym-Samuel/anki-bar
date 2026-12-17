#!/usr/bin/env bash
# Headless smoke test of the plugin inside the Catppuccin bar (run in `nix develop`).
#
#   tests/smoke.sh <outdir>
#
# Uses qsbar's scripts/smoke.sh (from the flake input), the plugin package and a
# data dir pre-seeded with the HSKStory deck (no AnkiWeb login: status loggedOut).
# Writes screenshots/logs under <outdir>/<case>/ and checks the logs.
set -euo pipefail
out=${1:?usage: tests/smoke.sh <outdir>}
here=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$out"
out=$(cd "$out" && pwd)
fail=0
ok()   { echo "ok: $1"; }
bad()  { echo "FAIL: $1"; fail=1; }
expect_log() { if grep -Eq "$2" "$1"; then ok "$3"; else bad "$3 (no /$2/ in $1)"; fi; }
count_log()  { grep -Ec "$2" "$1" || true; }

# QSBAR=<checkout> tests against another bar version than the flake input pins.
qsbar=${QSBAR:-$(nix eval --raw --impure --expr "(builtins.getFlake \"$here\").inputs.catppuccin-bar.outPath")}
plugin=$(nix build --no-link --print-out-paths "$here#default")
helper=$(nix build --no-link --print-out-paths "$here#helper")
seeded=$(nix build --no-link --print-out-paths "$here#seeded-data")

DECK='HSK 3.0 (2026) – HSK 1 Vocabulary · HSKStory'
nix eval --json --impure --expr "
  let f = builtins.getFlake \"$here\"; bar = f.inputs.catppuccin-bar.lib; d = bar.defaults;
      sys = builtins.currentSystem;
      tiles = map (t: if t.id == \"clock\" then { id = \"anki\"; col = 0; row = 0; w = 8; h = 4; } else t) d.dashboard.tiles;
      cfg = {
        bar = d.bar // { right = d.bar.right ++ [ \"anki\" ]; };
        dashboard = d.dashboard // { inherit tiles; };
        plugins = [ { package = f.packages.\${sys}.default; settings = { decks = [ \"$DECK\" ]; }; } ];
      };
      errors = bar.validate cfg;
  in if errors != [] then throw (toString errors) else bar.mkRuntimeConfig cfg" > "$out/config.json"

fresh_data() { # <dir>: a writable copy of the seeded data dir
  rm -rf "$1"; cp -r "$seeded" "$1"; chmod -R u+w "$1"
}

export QML_IMPORT_PATH="$plugin/lib/qt-6/qml${QML_IMPORT_PATH:+:$QML_IMPORT_PATH}"
# Qt Multimedia, as the bar adds it for this plugin (qtModules): videos in the Media tab
if [ -n "${ANKI_BAR_QTMULTIMEDIA:-}" ]; then
  export QML_IMPORT_PATH="$QML_IMPORT_PATH:$ANKI_BAR_QTMULTIMEDIA/lib/qt-6/qml"
  export QT_PLUGIN_PATH="$ANKI_BAR_QTMULTIMEDIA/lib/qt-6/plugins${QT_PLUGIN_PATH:+:$QT_PLUGIN_PATH}"
fi
export PATH="$helper/bin:$PATH"

# 1. Bar and dashboard with the pill and tile.
for mode in bar dashboard; do
  fresh_data "$out/data-$mode"
  ANKI_BAR_DATA="$out/data-$mode" WAIT=${WAIT:-6} "$qsbar/scripts/smoke.sh" "$mode" "$out/$mode" "$out/config.json" >/dev/null || fail=1
  expect_log "$out/$mode/$mode.log" 'anki-bar: state loggedOut' "$mode: helper state received"
  expect_log "$out/$mode/$mode.log" 'anki-bar: due [1-9]' "$mode: due count > 0"
done
echo "inspect: $out/bar/bar.png (pill 文 N at the right), $out/dashboard/dashboard.png (card tile top-left)"

# 2. Helper that can't start: restarts with backoff, bar keeps working.
fresh_data "$out/data-down"
ANKI_BAR_HELPER=false ANKI_BAR_DATA="$out/data-down" WAIT=8 \
  "$qsbar/scripts/smoke.sh" bar "$out/down" "$out/config.json" >/dev/null || fail=1
n=$(count_log "$out/down/bar.log" 'anki-bar: helper exited, restarting in')
if [ "$n" -ge 2 ]; then ok "helper restarts with backoff ($n attempts)"; else bad "helper restarts ($n attempts)"; fi


# 3. The keybind command opens the review window.
fresh_data "$out/data-open"
ANKI_BAR_DATA="$out/data-open" WAIT=6 IPC="anki open" \
  "$qsbar/scripts/smoke.sh" bar "$out/open" "$out/config.json" >/dev/null || fail=1
expect_log "$out/open/bar.log" 'anki-bar: window open' "IPC open shows the review window"
echo "inspect: $out/open/bar.png (centered review window with the card)"

# 4. Reveal + grade through IPC: due total drops by one (Easy graduates a new card).
fresh_data "$out/data-grade"
ANKI_BAR_DATA="$out/data-grade" WAIT=6 \
  HOOK="qs -p '$qsbar' ipc call anki open; qs -p '$qsbar' ipc call anki reveal; sleep 0.5; qs -p '$qsbar' ipc call anki answer 4" \
  "$qsbar/scripts/smoke.sh" dashboard "$out/grade" "$out/config.json" >/dev/null || fail=1
first=$(grep -Eo 'anki-bar: due [0-9]+' "$out/grade/dashboard.log" | head -1 | grep -Eo '[0-9]+$')
last=$(grep -Eo 'anki-bar: due [0-9]+' "$out/grade/dashboard.log" | tail -1 | grep -Eo '[0-9]+$')
if [ -n "$first" ] && [ "$last" -eq $((first - 1)) ]; then ok "grading via IPC: due $first -> $last"
else bad "grading via IPC: due ${first:-?} -> ${last:-?}"; fi
echo "inspect: $out/grade/dashboard.png (window with the next card)"


# 5. Revealed card in the window (by eye: tone colours, reading, meaning, example, grade buttons).
fresh_data "$out/data-reveal"
ANKI_BAR_DATA="$out/data-reveal" WAIT=6 \
  HOOK="qs -p '$qsbar' ipc call anki answer 4 2>/dev/null; qs -p '$qsbar' ipc call anki open; qs -p '$qsbar' ipc call anki reveal" \
  "$qsbar/scripts/smoke.sh" bar "$out/reveal" "$out/config.json" >/dev/null || fail=1
echo "inspect: $out/reveal/bar.png (revealed card, tone-coloured, with grade buttons)"


# 6. A helper binary that doesn't exist: still restarts with backoff, and says so.
fresh_data "$out/data-missing"
ANKI_BAR_HELPER=/nonexistent/anki-bar ANKI_BAR_DATA="$out/data-missing" WAIT=8 \
  "$qsbar/scripts/smoke.sh" bar "$out/missing" "$out/config.json" >/dev/null || fail=1
n=$(count_log "$out/missing/bar.log" 'anki-bar: helper exited, restarting in')
if [ "$n" -ge 2 ]; then ok "missing helper binary restarts with backoff ($n attempts)"; else bad "missing helper binary restarts ($n attempts)"; fi
expect_log "$out/missing/bar.log" 'anki-bar: hint helper not running' "missing helper: hint says so"

# 7. First run, not logged in, empty collection: the hint says to log in (not to import).
rm -rf "$out/data-empty"; mkdir -p "$out/data-empty"
ANKI_BAR_DATA="$out/data-empty" WAIT=6 \
  "$qsbar/scripts/smoke.sh" dashboard "$out/empty" "$out/config.json" >/dev/null || fail=1
expect_log "$out/empty/dashboard.log" 'anki-bar: hint .*run anki-bar login' "first run: hint says to log in"


# 8. Lookup: a selection finds matching words (driven via IPC; mouse selection does the same).
fresh_data "$out/data-lookup"
ANKI_BAR_DATA="$out/data-lookup" WAIT=6 \
  HOOK="qs -p '$qsbar' ipc call anki open; qs -p '$qsbar' ipc call anki reveal; qs -p '$qsbar' ipc call anki lookup 一下" \
  "$qsbar/scripts/smoke.sh" bar "$out/lookup" "$out/config.json" >/dev/null || fail=1
expect_log "$out/lookup/bar.log" 'anki-bar: lookup "一下": [3-9] matches' "lookup finds the word and its parts"
echo "inspect: $out/lookup/bar.png (lookup popup over the revealed card)"

# 9. Deck picker (D), daily limits and refresh from the window.
fresh_data "$out/data-ui"
ANKI_BAR_DATA="$out/data-ui" WAIT=6 \
  HOOK="qs -p '$qsbar' ipc call anki open; qs -p '$qsbar' ipc call anki limits 7 70; qs -p '$qsbar' ipc call anki sync; qs -p '$qsbar' ipc call anki pickDeck" \
  "$qsbar/scripts/smoke.sh" bar "$out/ui" "$out/config.json" >/dev/null || fail=1
expect_log "$out/ui/bar.log" 'anki-bar: limits 7/70' "limits set from the window"
expect_log "$out/ui/bar.log" 'anki-bar: state syncing' "refresh starts a sync"
expect_log "$out/ui/bar.log" 'anki-bar: deck picker open' "D / pickDeck opens the deck picker"
echo "inspect: $out/ui/bar.png (deck picker open)"


# 10. Nothing due: the tile shows today's numbers and a word from the deck (idleTile).
nix eval --json --impure --expr "
  let f = builtins.getFlake \"$here\"; bar = f.inputs.catppuccin-bar.lib; d = bar.defaults;
      sys = builtins.currentSystem;
      tiles = map (t: if t.id == \"clock\" then { id = \"anki\"; col = 0; row = 0; w = 8; h = 4; } else t) d.dashboard.tiles;
  in bar.mkRuntimeConfig {
    bar = d.bar; dashboard = d.dashboard // { inherit tiles; };
    plugins = [ { package = f.packages.\${sys}.default; settings = { decks = [ \"$DECK\" ]; newPerDay = 0; }; } ];
  }" > "$out/config-done.json"
fresh_data "$out/data-done"
ANKI_BAR_DATA="$out/data-done" WAIT=7 \
  "$qsbar/scripts/smoke.sh" dashboard "$out/done" "$out/config-done.json" >/dev/null || fail=1
expect_log "$out/done/dashboard.log" 'anki-bar: idle word .+' "idle tile shows a word from the deck"
echo "inspect: $out/done/dashboard.png (stats + a word in the tile)"
if grep -q 'select text to look it up' "$here/qml/ReviewWindow.qml"; then bad "footer still mentions selecting"; else ok "footer hint trimmed"; fi


# 11. Your own QML for the idle view (idleQml), with an image next to it; and a custom pill icon.
nix eval --json --impure --expr "
  let f = builtins.getFlake \"$here\"; bar = f.inputs.catppuccin-bar.lib; d = bar.defaults;
      sys = builtins.currentSystem;
      tiles = map (t: if t.id == \"clock\" then { id = \"anki\"; col = 0; row = 0; w = 8; h = 4; } else t) d.dashboard.tiles;
  in bar.mkRuntimeConfig {
    bar = d.bar // { right = d.bar.right ++ [ \"anki\" ]; }; dashboard = d.dashboard // { inherit tiles; };
    plugins = [ { package = f.packages.\${sys}.default; settings = {
      decks = [ \"$DECK\" ]; newPerDay = 0; pillIcon = \"A\";
      idleQml = \"$here/tests/fixtures/custom-idle/Idle.qml\"; }; } ];
  }" > "$out/config-custom.json"
fresh_data "$out/data-custom"
ANKI_BAR_DATA="$out/data-custom" WAIT=7 \
  "$qsbar/scripts/smoke.sh" dashboard "$out/custom" "$out/config-custom.json" >/dev/null || fail=1
expect_log "$out/custom/dashboard.log" 'custom idle: next in [0-9]+[mhd]' "idleQml is loaded and can read nextDueText"
echo "inspect: $out/custom/dashboard.png (big peach hours + purple square in the tile)"

# 12. A broken idleQml falls back to the normal idle view.
sed -E 's/"idleQml": ?"[^"]*"/"idleQml":"\/nonexistent\/Idle.qml"/' "$out/config-custom.json" > "$out/config-broken-idle.json"
fresh_data "$out/data-broken-idle"
ANKI_BAR_DATA="$out/data-broken-idle" WAIT=7 ALLOW='anki-bar: idleQml' \
  "$qsbar/scripts/smoke.sh" dashboard "$out/broken-idle" "$out/config-broken-idle.json" >/dev/null || fail=1
expect_log "$out/broken-idle/dashboard.log" 'anki-bar: idleQml .* failed to load; showing the default' "broken idleQml falls back"


# 13. A deck without a field mapping: big images are capped, the front is large.
fresh_data "$out/data-plain"
magick -size 1200x1200 xc:'#f38ba8' "$out/data-plain/collection.media/big.png"
ANKI_BAR_DATA="$out/data-plain" python3 - <<'PY'
import os
from anki.collection import Collection
col = Collection(os.environ["ANKI_BAR_DATA"] + "/collection.anki2")
note = col.new_note(col.models.by_name("Basic"))
note["Front"], note["Back"] = "一起", 'together<br><img src="big.png">'
col.add_note(note, col.decks.id("Plain"))
col.close()
PY
nix eval --json --impure --expr "
  let f = builtins.getFlake \"$here\"; bar = f.inputs.catppuccin-bar.lib; d = bar.defaults;
      sys = builtins.currentSystem;
  in bar.mkRuntimeConfig { bar = d.bar // { right = d.bar.right ++ [ \"anki\" ]; }; dashboard = d.dashboard;
    plugins = [ { package = f.packages.\${sys}.default; settings = { decks = [ \"Plain\" ]; }; } ]; }" > "$out/config-plain.json"
ANKI_BAR_DATA="$out/data-plain" WAIT=6 HOOK="qs -p '$qsbar' ipc call anki open" \
  "$qsbar/scripts/smoke.sh" bar "$out/plain-front" "$out/config-plain.json" >/dev/null || fail=1
ANKI_BAR_DATA="$out/data-plain" WAIT=6 HOOK="qs -p '$qsbar' ipc call anki open; qs -p '$qsbar' ipc call anki reveal" \
  "$qsbar/scripts/smoke.sh" bar "$out/plain-back" "$out/config-plain.json" >/dev/null || fail=1
# The image (pink) must fit inside the window: no pink at the top or bottom of the screen.
pink_rows=$(magick "$out/plain-back/bar.png" -crop 1920x120+0+0 +repage -fuzz 10% -fill black +opaque '#f38ba8' -fill white -opaque '#f38ba8' -format '%[fx:round(mean*w*h)]' info:)
if [ "$pink_rows" -eq 0 ]; then ok "unmapped card: image capped inside the window"; else bad "unmapped card: image reaches the top of the screen ($pink_rows px)"; fi
pink=$(magick "$out/plain-back/bar.png" -fuzz 10% -fill black +opaque '#f38ba8' -fill white -opaque '#f38ba8' -format '%[fx:round(mean*w*h)]' info:)
if [ "$pink" -gt 0 ]; then ok "unmapped card: image still shown ($pink px)"; else bad "unmapped card: image missing"; fi
echo "inspect: $out/plain-front/bar.png (large 一起) and $out/plain-back/bar.png (answer with a small pink square)"


# 14. The bar reloads the plugin from a new path (what a rebuild does with live reload):
#     the old helper is stopped and the new one takes over the collection.
if grep -q 'watchChanges: true' "$qsbar/CatppuccinBar/Config.qml" 2>/dev/null; then
  rm -rf "$out/plugin-v2"; cp -r "$plugin/lib/qt-6/qml/AnkiBar" "$out/plugin-v2"; chmod -R u+w "$out/plugin-v2"
  sed "s#$plugin/lib/qt-6/qml/AnkiBar#$out/plugin-v2#g" "$out/config.json" > "$out/config-v2.json"
  cp "$out/config.json" "$out/config-live.json"
  fresh_data "$out/data-handover"
  ANKI_BAR_DATA="$out/data-handover" WAIT=6 \
    HOOK="cp '$out/config-v2.json' '$out/config-live.json'; qs -p '$qsbar' ipc call bar reload; sleep 10; qs -p '$qsbar' ipc call anki open" \
    "$qsbar/scripts/smoke.sh" bar "$out/handover" "$out/config-live.json" >/dev/null || fail=1
  expect_log "$out/handover/bar.log" 'anki-bar: helper stopped \(no longer used\)' "old plugin copy stops its helper"
  after=$(sed -n '/helper stopped (no longer used)/,$p' "$out/handover/bar.log" | grep -c 'anki-bar: state ' || true)
  if [ "$after" -ge 1 ]; then ok "new helper took over after the reload ($after states)"; else bad "no helper state after the reload"; fi
  tail_err=$(sed -n '/helper stopped (no longer used)/,$p' "$out/handover/bar.log" | grep -c 'helper exited, restarting' || true)
  if [ "$tail_err" -le 1 ]; then ok "no restart loop after the handover ($tail_err restarts)"; else bad "restart loop after the handover ($tail_err restarts)"; fi
  echo "inspect: $out/handover/bar.png (window open, card shown, no 'helper not running')"
else
  echo "skip: handover case needs a bar with live reload (set QSBAR=/path/to/qsbar)"
fi


# 15. A lookup with many matches stays inside the card area and scrolls.
fresh_data "$out/data-many"
ANKI_BAR_DATA="$out/data-many" WAIT=6 \
  HOOK="qs -p '$qsbar' ipc call anki open; qs -p '$qsbar' ipc call anki reveal; qs -p '$qsbar' ipc call anki lookup 我想你们在家里学习中文" \
  "$qsbar/scripts/smoke.sh" bar "$out/many" "$out/config.json" >/dev/null || fail=1
expect_log "$out/many/bar.log" 'anki-bar: lookup "我想你们在家里学习中文": ([89]|1[0-9]|20) matches' "lookup with many matches"
expect_log "$out/many/bar.log" 'anki-bar: lookup popup scrolls' "long lookup popup is capped and scrolls"
echo "inspect: $out/many/bar.png (popup below the header, list cut off at the bottom of the card area)"


# 16. A card with a clip (as Wordfinch makes them): mapped by the built-in mapping; after the reveal the
#     Media tab (m) plays the clip.
fresh_data "$out/data-media"
media="$out/data-media/collection.media"
ffmpeg -loglevel error -y -f lavfi -i testsrc=size=640x360:rate=25:duration=3 -f lavfi -i sine=frequency=440:duration=3 \
  -c:v libvpx-vp9 -b:v 300k -c:a libopus -shortest "$media/wf-1-clip.webm"
ffmpeg -loglevel error -y -i "$media/wf-1-clip.webm" -frames:v 1 "$media/wf-1.png"
ffmpeg -loglevel error -y -i "$media/wf-1-clip.webm" -vn -c:a copy "$media/wf-1.webm"
ANKI_BAR_DATA="$out/data-media" python3 - <<'PY'
import os
from anki.collection import Collection
col = Collection(os.environ["ANKI_BAR_DATA"] + "/collection.anki2")
mm = col.models
nt = mm.new("wordfinch")
for f in ("Word", "Reading", "Meaning", "Sentence", "SentenceTranslation", "Screenshot", "Audio", "Source", "SentenceReading"):
    mm.add_field(nt, mm.new_field(f))
t = mm.new_template("Recognition")
t["qfmt"] = '<div class="word">{{Word}}</div>'
t["afmt"] = ('{{FrontSide}}<hr id="answer">{{Reading}}{{Meaning}}{{Audio}}{{Screenshot}}{{Sentence}}'
             '{{SentenceReading}}{{SentenceTranslation}}{{Source}}')
mm.add_template(nt, t)
mm.add_dict(nt)
note = col.new_note(mm.by_name("wordfinch"))
note["Word"], note["Meaning"] = "流利", "fluent"
note["Reading"] = 'liúlì <span class="tts">[anki:tts lang=zh_CN]流利[/anki:tts]</span>'
note["Sentence"], note["SentenceReading"] = "说一口<b>流利</b>的中文", "shuō yì kǒu liú lì de zhōng wén"
note["SentenceTranslation"], note["Audio"] = "speak fluent Chinese", "[sound:wf-1.webm]"
note["Screenshot"] = '<video src="wf-1-clip.webm" poster="wf-1.png" controls playsinline preload="metadata"></video>'
col.add_note(note, col.decks.id("WF"))
col.close()
PY
nix eval --json --impure --expr "
  let f = builtins.getFlake \"$here\"; bar = f.inputs.catppuccin-bar.lib; d = bar.defaults;
      sys = builtins.currentSystem;
  in bar.mkRuntimeConfig { bar = d.bar // { right = d.bar.right ++ [ \"anki\" ]; }; dashboard = d.dashboard;
    plugins = [ { package = f.packages.\${sys}.default; settings = { decks = [ \"WF\" ]; autoplayAudio = false; }; } ]; }" > "$out/config-media.json"
ANKI_BAR_DATA="$out/data-media" WAIT=6 HOOK="qs -p '$qsbar' ipc call anki open; qs -p '$qsbar' ipc call anki reveal" \
  "$qsbar/scripts/smoke.sh" bar "$out/media-card" "$out/config-media.json" >/dev/null || fail=1
ANKI_BAR_DATA="$out/data-media" WAIT=7 \
  HOOK="qs -p '$qsbar' ipc call anki open; qs -p '$qsbar' ipc call anki reveal; qs -p '$qsbar' ipc call anki media; sleep 1.5" \
  "$qsbar/scripts/smoke.sh" bar "$out/media" "$out/config-media.json" >/dev/null || fail=1
expect_log "$out/media/bar.log" 'anki-bar: media shown \(1\)' "m shows the Media tab"
expect_log "$out/media/bar.log" 'anki-bar: video playing' "the clip plays in the Media tab"
echo "inspect: $out/media-card/bar.png (wordfinch card: Card · Media tabs) and $out/media/bar.png (the clip)"

exit $fail
