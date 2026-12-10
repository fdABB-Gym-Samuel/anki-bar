import QtQuick
import QtQuick.Layouts
import CatppuccinBar

// Dashboard tile: the next due card. Click the card to reveal, then grade.
Tile {
    id: tile

    required property var settings
    property string pluginId: ""
    property bool expanded: false

    Component.onCompleted: { Anki.attach(); Anki.ensureStarted(settings); }
    Component.onDestruction: Anki.detach()
    onSettingsChanged: Anki.ensureStarted(settings)

    readonly property var st: Anki.state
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
                hideExampleReading: !tile.settings || tile.settings.hideExampleReading !== false
                hideExampleMeaning: !tile.settings || tile.settings.hideExampleMeaning !== false
                wordSize: Math.min(72, height * 0.5)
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
                settings: tile.settings
                toneColors: !tile.settings || tile.settings.toneColors !== false
            }

            Text {
                anchors.fill: parent
                visible: Anki.card === null && !Anki.idle
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                wrapMode: Text.Wrap
                color: Theme.subtext0
                font.family: Theme.font
                font.pixelSize: Theme.fontSize
                text: Anki.hint
            }
        }

        // Footer: grade buttons after the reveal.
        GradeButtons {
            Layout.fillWidth: true
            visible: Anki.revealed && Anki.card !== null
        }
    }
}
