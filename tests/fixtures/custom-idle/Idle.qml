import QtQuick
import CatppuccinBar
import AnkiBar

// Test fixture for `idleQml`: hours left in a vibrant colour, plus an image next to this file.
Item {
    Column {
        anchors.centerIn: parent
        spacing: 6
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: Anki.nextDueText
            color: Theme.peach
            font.pixelSize: 40
            font.bold: true
        }
        Image {
            anchors.horizontalCenter: parent.horizontalCenter
            source: "square.png"
            width: 40; height: 40
        }
    }
    property string due: Anki.nextDueText
    onDueChanged: if (due) console.info("custom idle: next in " + due)
}
