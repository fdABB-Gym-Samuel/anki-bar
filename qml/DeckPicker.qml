import QtQuick
import QtQuick.Layouts
import CatppuccinBar

// The active deck; click it (or press D) to pick another: your configured decks
// first, then every other deck in the collection. ↑/↓ + Enter work while open.
Item {
    id: picker
    implicitWidth: 120            // the name elides; a layout gives it whatever room is left
    implicitHeight: label.implicitHeight
    property real textScale: 1.0

    readonly property var configured: Anki.state ? Anki.state.decks : []
    readonly property var others: Anki.state && Anki.state.allDecks
        ? Anki.state.allDecks.filter(d => configured.indexOf(d) < 0) : []
    readonly property var all: configured.concat(others)
    property int highlighted: 0

    function open() {
        highlighted = Math.max(0, all.indexOf(Anki.state ? Anki.state.activeDeck : ""));
        Anki.deckPickerOpen = true;
    }
    function move(step) {
        if (all.length) highlighted = (highlighted + step + all.length) % all.length;
    }
    function choose(name) {
        if (name) Anki.setDeck(name);
        Anki.deckPickerOpen = false;
    }

    Text {
        id: label
        width: picker.width
        text: (Anki.state && Anki.state.activeDeck ? Anki.state.activeDeck : "No deck") + "  ▾"
        color: Theme.text
        font.family: Theme.font
        font.pixelSize: Math.round(15 * picker.textScale)
        font.bold: true
        elide: Text.ElideRight
        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: Anki.deckPickerOpen ? Anki.deckPickerOpen = false : picker.open()
        }
    }

    Rectangle {
        visible: Anki.deckPickerOpen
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
                model: picker.all
                Text {
                    required property string modelData
                    required property int index
                    text: modelData + (index === picker.configured.length - 1 && picker.others.length ? "\n" : "")
                    color: Anki.state && modelData === Anki.state.activeDeck ? Theme.mauve
                         : index < picker.configured.length ? Theme.text : Theme.subtext0
                    font.family: Theme.font
                    font.pixelSize: Math.round(15 * picker.textScale)
                    font.underline: index === picker.highlighted
                    topPadding: 4; bottomPadding: 4
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: picker.choose(parent.modelData)
                    }
                }
            }
        }
    }
}
