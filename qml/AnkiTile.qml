import QtQuick
import QtQuick.Layouts
import CatppuccinBar

// Dashboard tile: the next due card. Click the card to reveal, then grade.
Tile {
    id: tile

    required property var settings
    property string pluginId: ""
    property bool expanded: false

    Component.onCompleted: Anki.ensureStarted(settings)
    onSettingsChanged: Anki.ensureStarted(settings)

    readonly property var st: Anki.state
    readonly property bool missing: !!st && (st.activeDeck === null
        || (st.missingDecks || []).indexOf(st.activeDeck) >= 0)

    function fmtDuration(s) {
        if (s === null || s === undefined) return "";
        if (s < 3600) return Math.max(1, Math.round(s / 60)) + "m";
        if (s < 86400) return Math.round(s / 3600) + "h";
        return Math.round(s / 86400) + "d";
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Theme.tilePad
        spacing: 6

        // Header: deck + counts (new / learning / review, in Anki's colours).
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Text {
                Layout.fillWidth: true
                text: tile.st && tile.st.activeDeck ? tile.st.activeDeck : "Anki"
                color: Theme.subtext0
                font.family: Theme.font
                font.pixelSize: Theme.fontSizeSmall
                font.bold: true
                elide: Text.ElideRight
            }
            Repeater {
                model: tile.st ? [[tile.st.due.new, Theme.blue], [tile.st.due.learning, Theme.red],
                                  [tile.st.due.review, Theme.green]] : []
                Text {
                    required property var modelData
                    text: modelData[0]
                    color: modelData[1]
                    font.family: Theme.font
                    font.pixelSize: Theme.fontSizeSmall
                    font.bold: true
                }
            }
        }

        // Body: the card, or a status line.
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true

            CardView {
                anchors.fill: parent
                visible: Anki.card !== null
                card: Anki.card
                revealed: Anki.revealed
                toneColors: !tile.settings || tile.settings.toneColors !== false
                wordSize: Math.min(72, height * 0.5)
                MouseArea {
                    anchors.fill: parent
                    enabled: !Anki.revealed
                    cursorShape: Qt.PointingHandCursor
                    onClicked: Anki.reveal()
                }
            }

            Text {
                anchors.fill: parent
                visible: Anki.card === null
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                wrapMode: Text.Wrap
                color: Theme.subtext0
                font.family: Theme.font
                font.pixelSize: Theme.fontSize
                text: !tile.st ? "Starting…"
                    : tile.st.status === "error" ? tile.st.message
                    : tile.missing ? "Import " + ((tile.settings && tile.settings.decks) ? tile.settings.decks[0] : "your deck") + " in Anki and sync"
                    : tile.st.nextDueIn ? "Done for now · next in " + tile.fmtDuration(tile.st.nextDueIn)
                    : "Done for now"
            }
        }

        // Footer: grade buttons after the reveal.
        GradeButtons {
            Layout.fillWidth: true
            visible: Anki.revealed && Anki.card !== null
        }
    }
}
