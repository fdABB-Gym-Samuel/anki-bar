import Quickshell
import Quickshell.Wayland
import Quickshell.Hyprland
import QtQuick
import QtQuick.Layouts
import CatppuccinBar

// A focused review session on the focused monitor.
// Keys: Space/Enter reveal · 1–4 grade · U undo · D deck picker · R refresh (sync) ·
// Esc closes the popup/picker/panel, then the window. Clicking outside closes it.
// Select text in the example or meaning to look it up in your decks.
PanelWindow {
    id: win

    property var settings: null
    readonly property real textScale: settings && typeof settings.textScale === "number" ? settings.textScale : 1.25
    property bool limitsOpen: false

    visible: Anki.windowOpen
    screen: {
        const name = Hyprland.focusedMonitor ? Hyprland.focusedMonitor.name : "";
        return Quickshell.screens.find(s => s.name === name) || Quickshell.screens[0];
    }
    anchors { top: true; bottom: true; left: true; right: true }
    exclusionMode: ExclusionMode.Ignore
    color: "transparent"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "anki-bar"
    WlrLayershell.keyboardFocus: Anki.windowOpen ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None

    onVisibleChanged: {
        if (visible) keys.forceActiveFocus();
        else { limitsOpen = false; Anki.deckPickerOpen = false; Anki.clearLookup(); }
    }

    function closeTopmost() {
        if (Anki.lookupText !== "") Anki.clearLookup();
        else if (Anki.deckPickerOpen) Anki.deckPickerOpen = false;
        else if (limitsOpen) limitsOpen = false;
        else Anki.windowOpen = false;
    }

    component IconButton: Text {
        signal clicked()
        color: Theme.subtext0
        font.family: Theme.font
        font.pixelSize: Math.round(18 * win.textScale)
        MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor
                    onClicked: parent.clicked() }
    }

    // Backdrop: dim, click to close.
    Rectangle {
        anchors.fill: parent
        color: Qt.rgba(Theme.crust.r, Theme.crust.g, Theme.crust.b, 0.35)
        MouseArea { anchors.fill: parent; onClicked: Anki.windowOpen = false }
    }

    Rectangle {
        id: card
        width: Math.round(560 * win.textScale)
        height: Math.round(440 * win.textScale)
        anchors.centerIn: parent
        radius: Theme.tileRadius
        color: Theme.base
        border.width: 1
        border.color: Theme.surface1
        MouseArea { anchors.fill: parent }   // swallow clicks inside

        Item {
            id: keys
            anchors.fill: parent
            focus: true
            Keys.onPressed: (e) => {
                if (Anki.deckPickerOpen) {
                    if (e.key === Qt.Key_Down || e.key === Qt.Key_J) picker.move(1);
                    else if (e.key === Qt.Key_Up || e.key === Qt.Key_K) picker.move(-1);
                    else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) picker.choose(picker.all[picker.highlighted]);
                    else if (e.key === Qt.Key_Escape || e.key === Qt.Key_D) Anki.deckPickerOpen = false;
                    else return;
                    e.accepted = true;
                    return;
                }
                if (e.key === Qt.Key_Escape) win.closeTopmost();
                else if (e.key === Qt.Key_Space || e.key === Qt.Key_Return || e.key === Qt.Key_Enter) Anki.reveal();
                else if (e.key >= Qt.Key_1 && e.key <= Qt.Key_4) Anki.answer(e.key - Qt.Key_0);
                else if (e.key === Qt.Key_U) Anki.undo();
                else if (e.key === Qt.Key_D) picker.open();
                else if (e.key === Qt.Key_R) Anki.sync();
                else if (e.key === Qt.Key_M) Anki.toggleMedia();
                else if (Anki.mediaShown && (e.key === Qt.Key_Left || e.key === Qt.Key_H)) cardView.stepMedia(-1);
                else if (Anki.mediaShown && (e.key === Qt.Key_Right || e.key === Qt.Key_L)) cardView.stepMedia(1);
                else return;
                e.accepted = true;
            }
        }

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 20
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                z: 5
                DeckPicker { id: picker; Layout.fillWidth: true; Layout.minimumWidth: 0; textScale: win.textScale }
                Repeater {
                    model: Anki.state ? [[Anki.state.due.new, Theme.blue], [Anki.state.due.learning, Theme.red],
                                         [Anki.state.due.review, Theme.green]] : []
                    Text {
                        required property var modelData
                        text: modelData[0]
                        color: modelData[1]
                        font.family: Theme.font
                        font.pixelSize: Math.round(15 * win.textScale)
                        font.bold: true
                    }
                }
                Spinner { visible: Anki.status === "syncing"; running: visible; size: 16; color: Theme.sky }
                IconButton { visible: Anki.status !== "syncing"; text: "↻"; onClicked: Anki.sync() }
                IconButton { text: "⚙"; color: win.limitsOpen ? Theme.mauve : Theme.subtext0
                             onClicked: win.limitsOpen = !win.limitsOpen }
            }

            Text {
                Layout.fillWidth: true
                visible: text !== ""
                wrapMode: Text.Wrap
                color: Anki.status === "error" ? Theme.red : Theme.subtext0
                font.family: Theme.font
                font.pixelSize: Math.round(13 * win.textScale)
                text: !Anki.state ? "" : Anki.status === "loggedOut" || Anki.status === "offline"
                      || Anki.status === "error" ? Anki.state.message : ""
            }

            FullSyncPanel {
                Layout.fillWidth: true
                visible: Anki.status === "fullSyncRequired"
            }

            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: Anki.status !== "fullSyncRequired"

                CardView {
                    id: cardView
                    anchors.fill: parent
                    mediaTabs: true
                    showMedia: Anki.mediaShown
                    onMediaToggled: Anki.toggleMedia()
                    visible: Anki.card !== null
                    card: Anki.card
                    revealed: Anki.revealed
                    toneColors: !win.settings || win.settings.toneColors !== false
                    hideExampleReading: !win.settings || win.settings.hideExampleReading !== false
                    hideExampleMeaning: !win.settings || win.settings.hideExampleMeaning !== false
                    textScale: win.textScale
                    selectable: true
                    wordSize: Math.round(96 * win.textScale)
                    MouseArea {
                        anchors.fill: parent
                        enabled: !Anki.revealed
                        cursorShape: Qt.PointingHandCursor
                        onClicked: Anki.reveal()
                    }
                }
                IdleView {
                    anchors.fill: parent
                    visible: Anki.idle
                    settings: win.settings
                    textScale: win.textScale
                    toneColors: !win.settings || win.settings.toneColors !== false
                }
                Text {
                    anchors.centerIn: parent
                    visible: Anki.card === null && !Anki.idle
                    width: parent.width - 40
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    color: Theme.subtext0
                    font.family: Theme.font
                    font.pixelSize: Math.round(17 * win.textScale)
                    text: Anki.hint
                }

                LookupPopup {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    height: Math.min(implicitHeight, parent.height)   // longer lists scroll
                    z: 20
                    textScale: win.textScale
                    toneColors: !win.settings || win.settings.toneColors !== false
                }
                LimitsPanel {
                    visible: win.limitsOpen
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.top: parent.top
                    width: Math.min(parent.width, Math.round(420 * win.textScale))
                    z: 30
                    textScale: win.textScale
                    onClosed: win.limitsOpen = false
                }
            }

            GradeButtons {
                Layout.fillWidth: true
                visible: Anki.revealed && Anki.card !== null
                showKeys: true
            }

            Text {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                color: Theme.overlay0
                font.family: Theme.font
                font.pixelSize: Math.round(12 * win.textScale)
                text: (Anki.revealed ? "1–4 grade" : "space reveal")
                      + (Anki.revealed && Anki.mediaCount > 0 ? (Anki.mediaShown ? " · m card" : " · m media") : "")
                      + " · u undo · d deck · r refresh · esc close"
            }
        }
    }
}
