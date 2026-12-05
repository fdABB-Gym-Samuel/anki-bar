import Quickshell
import QtQuick

// Created once per shell: starts the helper even with no pill/tile placed.
// (The review window and keybind commands are added in the next step.)
Scope {
    required property var settings
    property string pluginId: ""

    Component.onCompleted: Anki.ensureStarted(settings)
    onSettingsChanged: Anki.ensureStarted(settings)
}
