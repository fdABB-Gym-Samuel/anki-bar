import QtQuick
import QtQuick.Layouts
import CatppuccinBar

// Draws one card: before the reveal the roles on its front, after it those
// on its back. Mapped cards are drawn in the bar's style (tone colours only
// after the reveal); other cards show Anki's own HTML, simplified.
Item {
    id: view

    property var card: null
    property bool revealed: false
    property bool toneColors: true
    property real wordSize: 56      // largest size for the word; shrinks to fit

    readonly property bool mapped: card !== null && card.mapped === true
    readonly property var roles: card === null ? [] : (mapped ? (revealed ? card.back : card.front) : [])
    function has(role) { return roles.indexOf(role) >= 0 && card[role] !== null && card[role] !== undefined; }

    readonly property string cjkFont: "Noto Sans CJK SC"

    function toneColor(t) {
        switch (t) {
        case 1: return Theme.red;
        case 2: return Theme.peach;
        case 3: return Theme.green;
        case 4: return Theme.blue;
        default: return Theme.subtext0;
        }
    }

    function esc(s) {
        return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    }

    // Segments -> rich text, coloured per tone only after the reveal.
    function segmentsHtml(segs, sep, plainColor) {
        if (!segs) return "";
        return segs.map(s => {
            const c = (revealed && toneColors && s.tone > 0) ? toneColor(s.tone) : plainColor;
            return "<span style=\"color:" + c + "\">" + esc(s.text) + "</span>";
        }).join(sep);
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 6
        visible: view.mapped

        Text {
            Layout.fillWidth: true
            Layout.fillHeight: !view.revealed
            Layout.preferredHeight: view.revealed ? view.wordSize * 0.9 : -1
            visible: view.has("word")
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            textFormat: Text.RichText
            text: view.segmentsHtml(view.card ? view.card.word : null, "", Theme.text)
            font.family: view.cjkFont
            font.pixelSize: view.wordSize
            fontSizeMode: Text.Fit
            minimumPixelSize: 18
        }
        Text {
            Layout.fillWidth: true
            visible: view.has("reading")
            horizontalAlignment: Text.AlignHCenter
            textFormat: Text.RichText
            text: view.segmentsHtml(view.card ? view.card.reading : null, " ", Theme.subtext1)
            font.family: Theme.font
            font.pixelSize: Theme.fontSizeLarge
            wrapMode: Text.Wrap
        }
        Text {
            Layout.fillWidth: true
            visible: view.has("meaning")
            horizontalAlignment: Text.AlignHCenter
            text: view.card && view.card.meaning ? view.card.meaning : ""
            color: Theme.text
            font.family: Theme.font
            font.pixelSize: view.revealed ? Theme.fontSize : Theme.fontSizeLarge
            wrapMode: Text.Wrap
            maximumLineCount: 3
            elide: Text.ElideRight
        }

        // Example sentence block.
        Rectangle {
            Layout.fillWidth: true
            Layout.topMargin: 4
            visible: view.has("example") || view.has("exampleMeaning")
            implicitHeight: ex.implicitHeight + 16
            radius: Theme.tilePad
            color: Qt.rgba(Theme.surface0.r, Theme.surface0.g, Theme.surface0.b, 0.6)

            RowLayout {
                anchors.fill: parent
                anchors.margins: 8
                spacing: 8
                ColumnLayout {
                    id: ex
                    Layout.fillWidth: true
                    spacing: 2
                    Text {
                        Layout.fillWidth: true
                        visible: view.has("example")
                        textFormat: Text.RichText
                        text: view.segmentsHtml(view.card ? view.card.example : null, "", Theme.text)
                        font.family: view.cjkFont
                        font.pixelSize: Theme.fontSizeLarge
                        wrapMode: Text.Wrap
                    }
                    Text {
                        Layout.fillWidth: true
                        visible: view.has("exampleReading")
                        textFormat: Text.RichText
                        text: view.segmentsHtml(view.card ? view.card.exampleReading : null, " ", Theme.subtext1)
                        font.family: Theme.font
                        font.pixelSize: Theme.fontSizeSmall
                        wrapMode: Text.Wrap
                    }
                    Text {
                        Layout.fillWidth: true
                        visible: view.has("exampleMeaning")
                        text: view.card && view.card.exampleMeaning ? view.card.exampleMeaning : ""
                        color: Theme.subtext0
                        font.family: Theme.font
                        font.pixelSize: Theme.fontSizeSmall
                        wrapMode: Text.Wrap
                    }
                }
                Text {
                    visible: view.has("exampleAudio")
                    text: "▶"
                    color: Theme.sky
                    font.pixelSize: Theme.fontSizeLarge
                    MouseArea {
                        anchors.fill: parent
                        anchors.margins: -6
                        cursorShape: Qt.PointingHandCursor
                        onClicked: Anki.playAudio(view.card.exampleAudio)
                    }
                }
            }
        }
        Item { Layout.fillHeight: view.revealed; visible: view.revealed }
    }

    // Unmapped note types: Anki's HTML, simplified by the helper.
    Text {
        anchors.fill: parent
        visible: view.card !== null && !view.mapped
        textFormat: Text.RichText
        text: !view.card || view.card.mapped ? "" : ((view.revealed ? view.card.answerHtml : view.card.questionHtml) || "")
        color: Theme.text
        font.family: view.cjkFont
        font.pixelSize: Theme.fontSizeLarge
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        wrapMode: Text.Wrap
        elide: Text.ElideRight
    }
}
