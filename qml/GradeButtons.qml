import QtQuick
import QtQuick.Layouts
import CatppuccinBar

// Again / Hard / Good / Easy, with the interval each would give.
RowLayout {
    id: row
    property bool showKeys: false   // show 1–4 hints (review window)
    spacing: 6

    Repeater {
        model: [["Again", Theme.red], ["Hard", Theme.peach], ["Good", Theme.green], ["Easy", Theme.blue]]
        Rectangle {
            id: btn
            required property var modelData
            required property int index
            Layout.fillWidth: true
            implicitHeight: 40
            radius: 10
            opacity: Anki.canGrade ? 1 : 0.5
            color: ma.containsMouse ? Qt.rgba(Theme.surface1.r, Theme.surface1.g, Theme.surface1.b, 0.9)
                                    : Qt.rgba(Theme.surface0.r, Theme.surface0.g, Theme.surface0.b, 0.8)
            Column {
                anchors.centerIn: parent
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: (row.showKeys ? (btn.index + 1) + " · " : "") + btn.modelData[0]
                    color: btn.modelData[1]
                    font.family: Theme.font
                    font.pixelSize: Theme.fontSizeSmall
                    font.bold: true
                }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: Anki.card && Anki.card.intervals ? Anki.card.intervals[btn.index] : ""
                    color: Theme.subtext0
                    font.family: Theme.font
                    font.pixelSize: 11
                }
            }
            MouseArea {
                id: ma
                anchors.fill: parent
                hoverEnabled: true
                enabled: Anki.canGrade
                cursorShape: Qt.PointingHandCursor
                onClicked: Anki.answer(btn.index + 1)
            }
        }
    }
}
