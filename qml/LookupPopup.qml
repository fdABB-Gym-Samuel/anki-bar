import Quickshell
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import CatppuccinBar

// Words from the collection matching the current selection (Anki.lookupResults).
Rectangle {
    id: pop
    visible: Anki.lookupText !== ""
    radius: 12
    color: Theme.mantle
    border.color: Theme.surface1
    // Natural height; whoever places the popup caps it (the list then scrolls).
    implicitHeight: header.implicitHeight + list.implicitHeight + 32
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
        anchors.fill: parent
        anchors.margins: 12
        spacing: 8

        RowLayout {
            id: header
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

        Flickable {
            id: flick
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentHeight: list.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {
                policy: flick.contentHeight > flick.height + 1 ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
            }
            readonly property bool scrolls: contentHeight > height + 1
            onScrollsChanged: if (scrolls) console.info("anki-bar: lookup popup scrolls")
            Connections {
                target: Anki
                function onLookupResultsChanged() { flick.contentY = 0; }
            }

            Column {
                id: list
                width: flick.width - 12   // room for the scrollbar
                spacing: 8

        Repeater {
            model: Anki.lookupResults
            RowLayout {
                required property var modelData
                width: list.width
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
    }
}
