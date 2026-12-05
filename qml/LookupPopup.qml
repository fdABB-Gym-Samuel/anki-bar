import Quickshell
import QtQuick
import QtQuick.Layouts
import CatppuccinBar

// Words from the collection matching the current selection (Anki.lookupResults).
Rectangle {
    id: pop
    visible: Anki.lookupText !== ""
    radius: 12
    color: Theme.mantle
    border.color: Theme.surface1
    implicitHeight: col.implicitHeight + 24
    property real textScale: 1.0
    property bool toneColors: true

    function toneColor(t) {
        return t === 1 ? Theme.red : t === 2 ? Theme.peach : t === 3 ? Theme.green
             : t === 4 ? Theme.blue : Theme.subtext0;
    }
    function segs(list, sep) {
        if (!list) return "";
        return list.map(s => "<span style=\"color:" + (toneColors && s.tone > 0 ? toneColor(s.tone) : Theme.text)
                        + "\">" + String(s.text).replace(/&/g, "&amp;").replace(/</g, "&lt;") + "</span>").join(sep);
    }

    MouseArea { anchors.fill: parent }   // keep clicks inside from closing anything

    ColumnLayout {
        id: col
        x: 12; y: 12
        width: parent.width - 24
        spacing: 8

        RowLayout {
            Layout.fillWidth: true
            Text {
                Layout.fillWidth: true
                text: "“" + Anki.lookupText + "”" + (Anki.lookupResults.length === 0 ? " — not in your decks" : "")
                color: Theme.subtext0
                font.family: "Noto Sans CJK SC"
                font.pixelSize: Math.round(14 * pop.textScale)
                elide: Text.ElideRight
            }
            Text {
                text: "copy"
                color: Theme.sky
                font.family: Theme.font
                font.pixelSize: Math.round(13 * pop.textScale)
                MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor
                            onClicked: Quickshell.clipboardText = Anki.lookupText }
            }
            Text {
                text: "✕"
                color: Theme.overlay0
                font.pixelSize: Math.round(14 * pop.textScale)
                MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor
                            onClicked: Anki.clearLookup() }
            }
        }

        Repeater {
            model: Anki.lookupResults
            RowLayout {
                required property var modelData
                Layout.fillWidth: true
                spacing: 10
                Text {
                    textFormat: Text.RichText
                    text: pop.segs(modelData.word, "")
                    font.family: "Noto Sans CJK SC"
                    font.pixelSize: Math.round(22 * pop.textScale)
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    Text {
                        visible: !!modelData.reading
                        textFormat: Text.RichText
                        text: pop.segs(modelData.reading, " ")
                        font.family: Theme.font
                        font.pixelSize: Math.round(14 * pop.textScale)
                    }
                    Text {
                        Layout.fillWidth: true
                        text: modelData.meaning || ""
                        color: Theme.subtext1
                        font.family: Theme.font
                        font.pixelSize: Math.round(14 * pop.textScale)
                        elide: Text.ElideRight
                    }
                }
                Text {
                    visible: !!modelData.audio
                    text: "▶"
                    color: Theme.sky
                    font.pixelSize: Math.round(18 * pop.textScale)
                    MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor
                                onClicked: Anki.playAudio(modelData.audio) }
                }
            }
        }
    }
}
