import Quickshell
import Quickshell.Wayland
import Quickshell.Hyprland
import QtQuick
import QtQuick.Layouts
import CatppuccinBar

// A focused review session on the focused monitor. Keys: Space/Enter reveal,
// 1–4 grade, U undo, D next deck, Esc close. Clicking outside closes it.
PanelWindow {
    id: win

    property var settings: null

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

    function nextDeck() {
        const decks = Anki.state ? Anki.state.decks : [];
        if (decks.length < 2) return;
        const i = decks.indexOf(Anki.state.activeDeck);
        Anki.setDeck(decks[(i + 1) % decks.length]);
    }

    // Backdrop: dim, click to close.
    Rectangle {
        anchors.fill: parent
        color: Qt.rgba(Theme.crust.r, Theme.crust.g, Theme.crust.b, 0.35)
        MouseArea { anchors.fill: parent; onClicked: Anki.windowOpen = false }
    }

    Rectangle {
        id: card
        width: 560
        height: 440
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
                if (e.key === Qt.Key_Escape) Anki.windowOpen = false;
                else if (e.key === Qt.Key_Space || e.key === Qt.Key_Return || e.key === Qt.Key_Enter) Anki.reveal();
                else if (e.key >= Qt.Key_1 && e.key <= Qt.Key_4) Anki.answer(e.key - Qt.Key_0);
                else if (e.key === Qt.Key_U) Anki.undo();
                else if (e.key === Qt.Key_D) win.nextDeck();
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
                spacing: 10
                z: 5
                DeckPicker { Layout.fillWidth: true }
                Repeater {
                    model: Anki.state ? [[Anki.state.due.new, Theme.blue], [Anki.state.due.learning, Theme.red],
                                         [Anki.state.due.review, Theme.green]] : []
                    Text {
                        required property var modelData
                        text: modelData[0]
                        color: modelData[1]
                        font.family: Theme.font
                        font.pixelSize: Theme.fontSize
                        font.bold: true
                    }
                }
                Spinner { visible: Anki.status === "syncing"; running: visible; size: 14; color: Theme.sky }
            }

            Text {
                Layout.fillWidth: true
                visible: text !== ""
                wrapMode: Text.Wrap
                color: Anki.status === "error" ? Theme.red : Theme.subtext0
                font.family: Theme.font
                font.pixelSize: Theme.fontSizeSmall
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
                    anchors.fill: parent
                    visible: Anki.card !== null
                    card: Anki.card
                    revealed: Anki.revealed
                    toneColors: !win.settings || win.settings.toneColors !== false
                    wordSize: 96
                    MouseArea {
                        anchors.fill: parent
                        enabled: !Anki.revealed
                        cursorShape: Qt.PointingHandCursor
                        onClicked: Anki.reveal()
                    }
                }
                Text {
                    anchors.centerIn: parent
                    visible: Anki.card === null
                    color: Theme.subtext0
                    font.family: Theme.font
                    font.pixelSize: Theme.fontSizeLarge
                    width: parent.width - 40
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    text: Anki.hint
                }
            }

            GradeButtons {
                Layout.fillWidth: true
                visible: Anki.revealed && Anki.card !== null
                showKeys: true
            }

            Text {
                Layout.alignment: Qt.AlignHCenter
                color: Theme.overlay0
                font.family: Theme.font
                font.pixelSize: 11
                text: Anki.revealed ? "1–4 grade · u undo · d deck · esc close"
                                    : "space reveal · u undo · d deck · esc close"
            }
        }
    }

    onVisibleChanged: if (visible) keys.forceActiveFocus()
}
