pragma Singleton

import Quickshell
import Quickshell.Io
import QtQuick

// Shared state for every pill, tile and window: runs the `anki-bar serve`
// helper, sends it requests and keeps the latest state it reports.
Singleton {
    id: anki

    // Latest helper state (see the design doc's "State"), or null before the first.
    property var state: null
    // Whether the current card's answer is shown (shared by tile and window).
    property bool revealed: false
    // The window shows the revealed card's pictures and videos (its Media tab) instead of the card.
    property bool mediaShown: false
    onRevealedChanged: if (!revealed) mediaShown = false
    readonly property int mediaCount: card && card.media ? card.media.length : 0
    property bool windowOpen: false
    property var settings: null
    property string helperStatus: "stopped"   // stopped | starting | running | restarting

    onWindowOpenChanged: {
        console.info("anki-bar: window " + (windowOpen ? "open" : "closed"));
        if (windowOpen) {
            if (card && !revealed && settings && settings.autoplayAudio !== false) {
                const a = frontAudio(card);
                if (a.length) playAudio(a[0]);
            }
        } else if (helperStatus === "running") {
            sync();   // closing a session sends its reviews
        }
    }

    readonly property var card: state ? state.card : null

    // What to show instead of a card (tile and window).
    readonly property string hint: {
        if (!state) return "Starting…";
        if (state.status === "error") return state.message || "Something went wrong";
        if (card) return "";
        if (state.status === "loggedOut" || state.status === "offline") return state.message;
        const missing = state.activeDeck === null || (state.missingDecks || []).indexOf(state.activeDeck) >= 0;
        if (missing) {
            const entries = settings && settings.decks ? settings.decks : [];
            const name = (state.missingDecks || [])[0] || deckName(entries[0]) || "your deck";
            const entry = entries.find(d => deckName(d) === name);
            if (entry && (entry.url || entry.file))   // the helper adds it after the next sync
                return state.message ? state.message : "Adding " + name + "…";
            return "Import " + name + " in Anki and sync";
        }
        if (state.nextDueIn) return "Done for now · next in " + fmtDuration(state.nextDueIn);
        return "Done for now";
    }
    onHintChanged: if (hint) console.info("anki-bar: hint " + hint)

    function deckName(entry) {
        return typeof entry === "string" ? entry : (entry && entry.name ? entry.name : "");
    }

    function fmtDuration(s) {
        if (s < 3600) return Math.max(1, Math.round(s / 60)) + "m";
        if (s < 86400) return Math.round(s / 3600) + "h";
        return Math.round(s / 86400) + "d";
    }
    readonly property string status: state ? state.status : "starting"
    readonly property int dueTotal: state ? state.due.new + state.due.learning + state.due.review : 0
    readonly property bool canGrade: revealed && card !== null && status !== "syncing"

    // ----- requests -----

    property int _nextId: 1
    property var _queue: []
    property int _backoff: 1

    property var _callbacks: ({})

    function _send(cmd, args, onReply) {
        const id = _nextId++;
        if (onReply) _callbacks[id] = onReply;
        const line = JSON.stringify({ id: id, cmd: cmd, args: args || {} });
        if (proc.running) proc.write(line + "\n");
        else _queue.push(line);
    }

    // ----- who is using the helper -----
    // Every pill, tile and root attaches while it exists. When the bar reloads the plugin
    // from a new path (e.g. after a rebuild) the old copy of this singleton loses all its
    // users and stops its helper, so the new copy's helper can open the collection.
    property int _users: 0
    property bool _stopping: false
    function attach() { _users++; unusedTimer.stop(); }
    function detach() { _users = Math.max(0, _users - 1); if (_users === 0) unusedTimer.restart(); }
    Timer {
        id: unusedTimer
        interval: 1000
        onTriggered: {
            if (anki._users > 0 || anki.helperStatus === "stopped") return;
            console.info("anki-bar: helper stopped (no longer used)");
            anki._stopping = true;
            restart.stop();
            if (proc.running) proc.running = false;
            else anki.helperStatus = "stopped";
        }
    }

    function ensureStarted(newSettings) {
        if (!newSettings) return;
        const changed = JSON.stringify(newSettings) !== JSON.stringify(settings);
        settings = newSettings;
        if (helperStatus === "stopped") _start();
        else if (changed) _send("configure", settings);
    }

    function reveal() {
        if (!card || revealed) return;
        revealed = true;
        if (settings && settings.autoplayAudio !== false) {
            for (const path of _backAudio(card)) { playAudio(path); break; }
        }
    }

    function toggleMedia() {
        if (!revealed || mediaCount === 0) return;
        mediaShown = !mediaShown;
        console.info("anki-bar: media " + (mediaShown ? "shown (" + mediaCount + ")" : "hidden"));
    }

    function answer(ease) {
        if (!canGrade || ease < 1 || ease > 4) return;
        _send("answer", { cardId: card.id, ease: ease });
        revealed = false;
    }

    // ----- nothing due: the idle view (settings.idleTile) -----

    // True when there is simply nothing to review right now (not an error or setup state).
    readonly property bool idle: !!state && card === null && state.activeDeck !== null
        && ["ready", "syncing", "offline", "loggedOut"].indexOf(state.status) >= 0
        && (state.missingDecks || []).indexOf(state.activeDeck) < 0
    property var idleWord: null
    // "15h", "25m", "2d" until something is due (empty while cards are due). For idleQml.
    readonly property string nextDueText: state && state.nextDueIn ? fmtDuration(state.nextDueIn) : ""
    onIdleChanged: if (idle && !idleWord) fetchIdleWord()

    function fetchIdleWord() {
        _send("randomWord", {}, (msg) => {
            idleWord = msg.ok ? msg.result : null;
            if (idleWord && idleWord.word)
                console.info("anki-bar: idle word " + idleWord.word.map(s => s.text).join(""));
        });
    }

    // ----- lookup (selecting words), limits, deck picker -----

    property string lookupText: ""
    property var lookupResults: []
    property bool deckPickerOpen: false
    onDeckPickerOpenChanged: if (deckPickerOpen) console.info("anki-bar: deck picker open")

    function lookup(text) {
        const t = String(text || "").trim();
        if (!t) { clearLookup(); return; }
        lookupText = t;
        _send("lookup", { text: t, limit: 20 }, (msg) => {
            if (t !== lookupText) return;   // a newer selection won
            lookupResults = msg.ok ? msg.result : [];
            console.info("anki-bar: lookup \"" + t + "\": " + lookupResults.length + " matches");
        });
    }
    function clearLookup() { lookupText = ""; lookupResults = []; }

    function setLimits(newPerDay, reviewsPerDay) {
        console.info("anki-bar: limits " + newPerDay + "/" + reviewsPerDay);
        _send("setLimits", { newPerDay: newPerDay, reviewsPerDay: reviewsPerDay });
    }

    function undo() { _send("undo"); revealed = false; }
    function setDeck(name) { _send("setDeck", { name: name }); revealed = false; }
    function sync() { _send("sync"); }
    function resolveFullSync(direction) { _send("resolveFullSync", { direction: direction }); }

    // Audio on the front of `c` (played when a card appears in the review window).
    function frontAudio(c) {
        if (!c) return [];
        if (!c.mapped) return c.audioQuestion || [];
        const out = [];
        if (c.front.indexOf("audio") >= 0 && c.audio) out.push(c.audio);
        if (c.front.indexOf("exampleAudio") >= 0 && c.exampleAudio) out.push(c.exampleAudio);
        return out;
    }

    // Audio that appears only once the answer is shown.
    function _backAudio(c) {
        if (!c.mapped) return c.audioAnswer || [];
        const out = [];
        if (c.back.indexOf("audio") >= 0 && c.front.indexOf("audio") < 0 && c.audio) out.push(c.audio);
        return out;
    }

    function playAudio(path) {
        if (!path) return;
        const p = player.createObject(anki, { path: path });
        p.running = true;
    }

    Component {
        id: player
        Process {
            property string path
            property bool fallback: false
            command: fallback ? ["mpv", "--no-video", "--really-quiet", path] : ["pw-play", path]
            onExited: (code) => {
                if (code !== 0 && !fallback) { fallback = true; running = true; }
                else destroy();
            }
        }
    }

    // ----- helper process -----

    readonly property var _command: {
        const custom = Quickshell.env("ANKI_BAR_HELPER");
        const cmd = custom ? custom.split(" ") : ["anki-bar", "serve"];
        // Through sh, so a missing binary is an ordinary exit (127) and the restart runs.
        return ["/bin/sh", "-c", "exec \"$0\" \"$@\""].concat(cmd);
    }

    function _start() {
        _stopping = false;
        helperStatus = helperStatus === "stopped" ? "starting" : "restarting";
        proc.running = true;
    }

    function _handle(line) {
        let msg;
        try { msg = JSON.parse(line); } catch (e) {
            console.warn("anki-bar: unreadable helper output: " + line);
            return;
        }
        if (msg.event === "state") {
            const oldId = card ? card.id : null;
            state = msg.state;
            _backoff = 1;
            console.info("anki-bar: state " + state.status);
            console.info("anki-bar: due " + dueTotal);
            if (!card || card.id !== oldId) {
                revealed = false;
                clearLookup();
                if (windowOpen && card && settings && settings.autoplayAudio !== false) {
                    const a = frontAudio(card);
                    if (a.length) playAudio(a[0]);
                }
            }
        } else if (msg.id !== undefined && _callbacks[msg.id]) {
            const cb = _callbacks[msg.id];
            delete _callbacks[msg.id];
            cb(msg);
        }
        if (msg.ok === false) {
            console.warn("anki-bar: request " + msg.id + " failed: " + msg.error);
        }
    }

    Process {
        id: proc
        command: anki._command
        stdinEnabled: true
        stdout: SplitParser { onRead: (line) => anki._handle(line) }
        stderr: SplitParser { onRead: (line) => console.info("anki-bar helper: " + line) }

        onRunningChanged: {
            if (!running) return;
            anki.helperStatus = "running";
            anki._send("configure", anki.settings);
            const pending = anki._queue;
            anki._queue = [];
            for (const line of pending) write(line + "\n");
        }

        onExited: (code) => {
            if (anki._stopping) {           // stopped on purpose: no restart
                anki._stopping = false;
                anki.helperStatus = "stopped";
                return;
            }
            const wait = anki._backoff;
            anki._backoff = Math.min(60, anki._backoff * 2);
            anki.helperStatus = "restarting";
            anki.state = Object.assign({}, anki.state || {
                due: { new: 0, learning: 0, review: 0 }, card: null, decks: [], missingDecks: [],
                configErrors: [], unsyncedReviews: 0
            }, { status: "error", message: "helper not running", card: null });
            console.warn("anki-bar: helper exited, restarting in " + wait + "s");
            restart.interval = wait * 1000;
            restart.start();
        }
    }

    Timer {
        id: restart
        repeat: false
        onTriggered: anki._start()
    }
}
