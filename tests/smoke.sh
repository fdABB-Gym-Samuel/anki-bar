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

qsbar=$(nix eval --raw --impure --expr "(builtins.getFlake \"$here\").inputs.catppuccin-bar.outPath")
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

exit $fail
