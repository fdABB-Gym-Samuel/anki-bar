import QtQuick
import QtQuick.Layouts
import CatppuccinBar

// Draws one card: before the reveal the roles on its front, after it those
// on its back. Mapped cards are drawn in the bar's style (tone colours only
// after the reveal); other cards show Anki's own HTML, simplified.
//
// With `selectable`, the word, meaning and example can be selected with the
// mouse; a selection looks the text up in the collection (Anki.lookup).
Item {
    id: view

    property var card: null
    property bool revealed: false
    property bool toneColors: true
    property real wordSize: 56          // largest size for the word; shrinks to fit
    property real textScale: 1.0        // multiplies every other text size
    property bool hideExampleReading: true
    property bool hideExampleMeaning: true
    property bool selectable: false

    readonly property bool mapped: card !== null && card.mapped === true
    readonly property var roles: card === null ? [] : (mapped ? (revealed ? card.back : card.front) : [])
    function has(role) { return roles.indexOf(role) >= 0 && card[role] !== null && card[role] !== undefined; }

    // The example's reading and translation stay hidden until it is clicked (per card).
    property bool exampleReadingShown: false
    onCardChanged: exampleReadingShown = false
    readonly property bool showExampleReading: !hideExampleReading || exampleReadingShown
    readonly property bool showExampleMeaning: !hideExampleMeaning || exampleReadingShown
    readonly property string hiddenExampleLabel: {
        const hidden = [];
        if (has("exampleReading") && !showExampleReading) hidden.push("pinyin");
        if (has("exampleMeaning") && !showExampleMeaning) hidden.push("translation");
        return hidden.length ? "show " + hidden.join(" & ") : "";
    }

    readonly property string cjkFont: "Noto Sans CJK SC"
    readonly property real readingSize: Math.round(20 * textScale)
    readonly property real meaningSize: Math.round(17 * textScale)
    readonly property real exampleSize: Math.round(20 * textScale)
    readonly property real smallSize: Math.round(15 * textScale)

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

    // Text that can be selected (window) or not (tile); a finished selection looks it up.
    component CardText: TextEdit {
        readOnly: true
        selectByMouse: view.selectable
        activeFocusOnPress: false
        textFormat: TextEdit.RichText
        wrapMode: TextEdit.Wrap
        selectionColor: Qt.rgba(Theme.mauve.r, Theme.mauve.g, Theme.mauve.b, 0.35)
        selectedTextColor: Theme.text
        onSelectedTextChanged: if (view.selectable) lookupTimer.restart()
        Timer {
            id: lookupTimer
            interval: 350
            onTriggered: Anki.lookup(parent.selectedText)
        }
    }

    component PlayButton: Text {
        property string path
        text: "▶"
        color: Theme.sky
        font.pixelSize: view.readingSize
        MouseArea {
            anchors.fill: parent
            anchors.margins: -8
            cursorShape: Qt.PointingHandCursor
            onClicked: Anki.playAudio(parent.path)
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: Math.round(8 * view.textScale)
        visible: view.mapped

        Text {
            Layout.fillWidth: true
            Layout.fillHeight: !view.revealed
            Layout.preferredHeight: view.revealed ? view.wordSize * 1.1 : -1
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

        // Reading, with ▶ for the word's own audio.
        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            spacing: 10
            visible: view.has("reading") || view.has("audio")
            Text {
                visible: view.has("reading")
                textFormat: Text.RichText
                text: view.segmentsHtml(view.card ? view.card.reading : null, " ", Theme.subtext1)
                font.family: Theme.font
                font.pixelSize: view.readingSize
            }
            PlayButton {
                visible: view.has("audio")
                path: view.card && view.card.audio ? view.card.audio : ""
            }
        }

        CardText {
            Layout.fillWidth: true
            visible: view.has("meaning")
            horizontalAlignment: TextEdit.AlignHCenter
            text: view.esc(view.card && view.card.meaning ? view.card.meaning : "")
            color: Theme.text
            font.family: Theme.font
            font.pixelSize: view.meaningSize
        }

        // Example sentence block. Click it to show/hide its pinyin.
        Rectangle {
            Layout.fillWidth: true
            Layout.topMargin: 4
            visible: view.has("example") || view.has("exampleMeaning")
            implicitHeight: ex.implicitHeight + 20
            radius: Theme.tilePad
            color: Qt.rgba(Theme.surface0.r, Theme.surface0.g, Theme.surface0.b, 0.6)

            MouseArea {
                anchors.fill: parent
                enabled: (view.has("exampleReading") && view.hideExampleReading)
                         || (view.has("exampleMeaning") && view.hideExampleMeaning)
                cursorShape: Qt.PointingHandCursor
                onClicked: view.exampleReadingShown = !view.exampleReadingShown
            }

            RowLayout {
                anchors.fill: parent
                anchors.margins: 10
                spacing: 10
                ColumnLayout {
                    id: ex
                    Layout.fillWidth: true
                    spacing: 4
                    CardText {
                        Layout.fillWidth: true
                        visible: view.has("example")
                        text: view.segmentsHtml(view.card ? view.card.example : null, "", Theme.text)
                        font.family: view.cjkFont
                        font.pixelSize: view.exampleSize
                    }
                    Text {
                        visible: view.hiddenExampleLabel !== ""
                        text: view.hiddenExampleLabel
                        color: Theme.overlay0
                        font.family: Theme.font
                        font.pixelSize: view.smallSize
                    }
                    Text {
                        Layout.fillWidth: true
                        visible: view.has("exampleReading") && view.showExampleReading
                        textFormat: Text.RichText
                        wrapMode: Text.Wrap
                        text: view.segmentsHtml(view.card ? view.card.exampleReading : null, " ", Theme.subtext1)
                        font.family: Theme.font
                        font.pixelSize: view.smallSize
                    }
                    CardText {
                        Layout.fillWidth: true
                        visible: view.has("exampleMeaning") && view.showExampleMeaning
                        text: view.esc(view.card && view.card.exampleMeaning ? view.card.exampleMeaning : "")
                        color: Theme.subtext0
                        font.family: Theme.font
                        font.pixelSize: view.smallSize
                    }
                }
                PlayButton {
                    visible: view.has("exampleAudio")
                    path: view.card && view.card.exampleAudio ? view.card.exampleAudio : ""
                }
            }
        }
        Item { Layout.fillHeight: view.revealed; visible: view.revealed }
    }

    // Unmapped note types: Anki's HTML, simplified by the helper.
    CardText {
        anchors.fill: parent
        visible: view.card !== null && !view.mapped
        text: !view.card || view.card.mapped ? "" : ((view.revealed ? view.card.answerHtml : view.card.questionHtml) || "")
        color: Theme.text
        font.family: view.cjkFont
        // The front is usually one word or a short prompt: show it large, like mapped cards.
        font.pixelSize: view.revealed ? Math.round(22 * view.textScale) : Math.round(44 * view.textScale)
        horizontalAlignment: TextEdit.AlignHCenter
        verticalAlignment: TextEdit.AlignVCenter
    }
}
