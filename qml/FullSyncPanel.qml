import QtQuick
import QtQuick.Layouts
import CatppuccinBar

// Shown when Anki needs a one-way sync: says what each choice loses.
ColumnLayout {
    id: panel
    spacing: 10
    readonly property var st: Anki.state
    readonly property bool uploadOnly: !!st && st.fullSync === "upload"
    readonly property int local: st ? st.unsyncedReviews : 0

    Text {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        color: Theme.text
        font.family: Theme.font
        font.pixelSize: Theme.fontSize
        text: panel.uploadOnly
            ? "AnkiWeb has no collection yet. Upload this one?"
            : "This collection and AnkiWeb have changed in ways that can't be merged. Choose which one to keep."
    }

    component Choice: Rectangle {
        id: choice
        property string title
        property string detail
        property color accent
        signal chosen()
        Layout.fillWidth: true
        implicitHeight: col.implicitHeight + 20
        radius: 10
        color: ma.containsMouse ? Qt.rgba(Theme.surface1.r, Theme.surface1.g, Theme.surface1.b, 0.9)
                                : Qt.rgba(Theme.surface0.r, Theme.surface0.g, Theme.surface0.b, 0.8)
        Column {
            id: col
            x: 12; y: 10
            width: parent.width - 24
            Text { text: choice.title; color: choice.accent; font.family: Theme.font; font.pixelSize: Theme.fontSize; font.bold: true }
            Text { width: parent.width; text: choice.detail; wrapMode: Text.Wrap; color: Theme.subtext0; font.family: Theme.font; font.pixelSize: Theme.fontSizeSmall }
        }
        MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: choice.chosen() }
    }

    Choice {
        visible: !panel.uploadOnly
        title: "Download from AnkiWeb"
        accent: Theme.blue
        detail: "Replaces this collection with AnkiWeb's. Loses " + panel.local
                + " review" + (panel.local === 1 ? "" : "s") + " made here since the last sync."
        onChosen: Anki.resolveFullSync("download")
    }
    Choice {
        title: "Upload to AnkiWeb"
        accent: Theme.peach
        detail: panel.uploadOnly ? "Puts this collection on AnkiWeb; other devices then download it."
                : "Replaces AnkiWeb's collection with this one. Loses changes made on your other devices since their last sync."
        onChosen: Anki.resolveFullSync("upload")
    }
}
