import QtQuick
import QtQuick.Layouts
import CatppuccinBar

// Shown when nothing is due. What it contains is the `idleTile` setting, in order:
//   "stats": today's reviews, cards learned, due tomorrow
//   "word":  a word you've studied (click for another; ▶ plays it)
// The "Done for now · next in …" line is always on top.
Item {
    id: idle
    clip: true
    property var settings: null
    property real textScale: 1.0
    property bool toneColors: true

    readonly property var parts: settings && Array.isArray(settings.idleTile) ? settings.idleTile : ["stats", "word"]
    readonly property var today: Anki.state && Anki.state.today ? Anki.state.today : null

    function toneColor(t) {
        return t === 1 ? Theme.red : t === 2 ? Theme.peach : t === 3 ? Theme.green
             : t === 4 ? Theme.blue : Theme.text;
    }
    function segs(list, sep) {
        if (!list) return "";
        return list.map(s => "<span style=\"color:" + (toneColors ? toneColor(s.tone) : Theme.text) + "\">"
                        + String(s.text).replace(/&/g, "&amp;").replace(/</g, "&lt;") + "</span>").join(sep);
    }

    // Your own QML instead (settings.idleQml: a path). It can `import AnkiBar` (the Anki
    // singleton: state, hint, nextDueText, idleWord, fetchIdleWord(), playAudio()) and
    // `import CatppuccinBar` (Theme). If it doesn't load, the default view is shown.
    readonly property string customPath: settings && typeof settings.idleQml === "string" ? settings.idleQml : ""
    Loader {
        id: custom
        anchors.fill: parent
        active: idle.customPath !== ""
        source: !active ? "" : (idle.customPath.startsWith("/") ? "file://" + idle.customPath : idle.customPath)
        onLoaded: {
            if ("settings" in item) item.settings = Qt.binding(() => idle.settings);
            if ("textScale" in item) item.textScale = Qt.binding(() => idle.textScale);
        }
        onStatusChanged: if (status === Loader.Error)
            console.warn("anki-bar: idleQml " + idle.customPath + " failed to load; showing the default")
    }

    ColumnLayout {
        anchors.fill: parent
        visible: custom.status !== Loader.Ready
        spacing: Math.round(10 * idle.textScale)

        Text {
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            text: Anki.hint
            color: Theme.subtext0
            font.family: Theme.font
            font.pixelSize: Math.round(15 * idle.textScale)
            elide: Text.ElideRight
        }

        Text {
            Layout.fillWidth: true
            visible: idle.parts.indexOf("stats") >= 0 && idle.today !== null
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
            color: Theme.overlay0
            font.family: Theme.font
            font.pixelSize: Math.round(13 * idle.textScale)
            text: !idle.today ? "" : idle.today.reviewed + " today · " + idle.today.learned + " learned · "
                  + idle.today.dueTomorrow + " tomorrow"
        }

        // A word from the deck.
        Rectangle {
            id: box
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 0
            clip: true
            visible: idle.parts.indexOf("word") >= 0 && Anki.idleWord !== null
            radius: Theme.tilePad
            color: ma.containsMouse ? Qt.rgba(Theme.surface0.r, Theme.surface0.g, Theme.surface0.b, 0.8)
                                    : Qt.rgba(Theme.surface0.r, Theme.surface0.g, Theme.surface0.b, 0.5)
            MouseArea {
                id: ma
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: Anki.fetchIdleWord()
            }
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 10
                spacing: 2
                Text {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    textFormat: Text.RichText
                    text: idle.segs(Anki.idleWord ? Anki.idleWord.word : null, "")
                    font.family: "Noto Sans CJK SC"
                    font.pixelSize: Math.round(44 * idle.textScale)
                    fontSizeMode: Text.Fit
                    minimumPixelSize: 16
                }
                RowLayout {
                    Layout.alignment: Qt.AlignHCenter
                    spacing: 8
                    visible: box.height > 90 * idle.textScale
                    Text {
                        visible: !!(Anki.idleWord && Anki.idleWord.reading)
                        textFormat: Text.RichText
                        text: idle.segs(Anki.idleWord ? Anki.idleWord.reading : null, " ")
                        font.family: Theme.font
                        font.pixelSize: Math.round(15 * idle.textScale)
                    }
                    Text {
                        visible: !!(Anki.idleWord && Anki.idleWord.audio)
                        text: "▶"
                        color: Theme.sky
                        font.pixelSize: Math.round(15 * idle.textScale)
                        MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor
                                    onClicked: Anki.playAudio(Anki.idleWord.audio) }
                    }
                }
                Text {
                    Layout.fillWidth: true
                    visible: box.height > 120 * idle.textScale
                    horizontalAlignment: Text.AlignHCenter
                    text: Anki.idleWord && Anki.idleWord.meaning ? Anki.idleWord.meaning : ""
                    color: Theme.subtext1
                    font.family: Theme.font
                    font.pixelSize: Math.round(14 * idle.textScale)
                    elide: Text.ElideRight
                }
            }
        }
        Item { Layout.fillHeight: true; visible: idle.parts.indexOf("word") < 0 || Anki.idleWord === null }
    }
}
