import QtQuick
import QtQuick.Layouts
import CatppuccinBar

// The active deck; click to pick another configured deck.
Item {
    id: picker
    implicitWidth: label.implicitWidth
    implicitHeight: label.implicitHeight
    property bool open: false
    readonly property var decks: Anki.state ? Anki.state.decks : []

    Text {
        id: label
        width: picker.width
        text: (Anki.state && Anki.state.activeDeck ? Anki.state.activeDeck : "No deck")
              + (picker.decks.length > 1 ? "  ▾" : "")
        color: Theme.text
        font.family: Theme.font
        font.pixelSize: Theme.fontSize
        font.bold: true
        elide: Text.ElideRight
        MouseArea {
            anchors.fill: parent
            enabled: picker.decks.length > 1
            cursorShape: Qt.PointingHandCursor
            onClicked: picker.open = !picker.open
        }
    }

    Rectangle {
        visible: picker.open
        z: 10
        y: label.height + 6
        width: Math.max(picker.width, list.implicitWidth + 24)
        height: list.implicitHeight + 12
        radius: 10
        color: Theme.mantle
        border.color: Theme.surface1
        Column {
            id: list
            x: 12; y: 6
            Repeater {
                model: picker.decks
                Text {
                    required property string modelData
                    text: modelData
                    color: Anki.state && modelData === Anki.state.activeDeck ? Theme.mauve : Theme.text
                    font.family: Theme.font
                    font.pixelSize: Theme.fontSize
                    topPadding: 4; bottomPadding: 4
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: { Anki.setDeck(parent.modelData); picker.open = false; }
                    }
                }
            }
        }
    }
}
