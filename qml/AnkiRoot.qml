import Quickshell
import Quickshell.Io
import QtQuick

// Created once per shell: starts the helper, owns the review window and the
// keybind commands:  catppuccin-bar ipc call anki toggle
Scope {
    id: root
    required property var settings
    property string pluginId: ""

    Component.onCompleted: { Anki.attach(); Anki.ensureStarted(settings); }
    Component.onDestruction: Anki.detach()
    onSettingsChanged: Anki.ensureStarted(settings)

    ReviewWindow { settings: root.settings }

    IpcHandler {
        target: "anki"
        function toggle(): void { Anki.windowOpen = !Anki.windowOpen; }
        function open(): void { Anki.windowOpen = true; }
        function close(): void { Anki.windowOpen = false; }
        function sync(): void { Anki.sync(); }
        function reveal(): void { Anki.reveal(); }
        function media(): void { Anki.toggleMedia(); }
        function answer(ease: int): void { Anki.answer(ease); }
        function lookup(text: string): void { Anki.lookup(text); }
        function limits(newPerDay: int, reviewsPerDay: int): void { Anki.setLimits(newPerDay, reviewsPerDay); }
        function pickDeck(): void { Anki.windowOpen = true; Anki.deckPickerOpen = true; }
    }
}
