import QtQuick
import CatppuccinBar

// Top-bar item: 文 + cards due today in the active deck. Click: review window.
Pill {
    id: pill

    required property var settings
    property string pluginId: ""

    Component.onCompleted: { Anki.attach(); Anki.ensureStarted(settings); }
    Component.onDestruction: Anki.detach()
    onSettingsChanged: Anki.ensureStarted(settings)

    visible: !!settings && Array.isArray(settings.decks) && settings.decks.length > 0

    readonly property string status: Anki.status
    icon: settings && typeof settings.pillIcon === "string" ? settings.pillIcon : "文"
    iconSize: 20
    label: status === "syncing" ? "" : String(Anki.dueTotal)
    accent: status === "error" || status === "fullSyncRequired" ? Theme.red
          : status === "offline" || status === "loggedOut" || status === "starting" ? Theme.overlay0
          : status === "syncing" ? Theme.sky
          : Theme.mauve
    labelColor: status === "offline" || status === "loggedOut" ? Theme.subtext0 : Theme.text
    active: Anki.windowOpen
    onClicked: Anki.windowOpen = !Anki.windowOpen

    Spinner {
        visible: pill.status === "syncing"
        running: visible
        size: 14
        color: Theme.sky
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
    }
}
