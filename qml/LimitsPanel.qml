import QtQuick
import QtQuick.Layouts
import CatppuccinBar

// Daily limits for the active deck; saved into its Anki options (synced to other devices).
Rectangle {
    id: panel
    radius: 12
    color: Theme.mantle
    border.color: Theme.surface1
    implicitHeight: col.implicitHeight + 24
    property real textScale: 1.0
    signal closed()

    readonly property var limits: Anki.state ? Anki.state.limits : null
    property int newPerDay: 0
    property int reviewsPerDay: 0
    property bool edited: false   // unsaved changes: don't overwrite them with incoming values
    function load() {
        if (limits) { newPerDay = limits.newPerDay; reviewsPerDay = limits.reviewsPerDay; }
    }
    // Follow the deck's current limits (a sync, another device, a deck switch) until edited.
    onLimitsChanged: if (!edited) load()
    onVisibleChanged: { edited = false; load(); }
    Component.onCompleted: load()

    MouseArea { anchors.fill: parent }

    component Stepper: RowLayout {
        id: st
        property string label
        property int value
        signal changed(int v)
        spacing: 8
        Text { Layout.fillWidth: true; text: st.label; color: Theme.text; font.family: Theme.font
               font.pixelSize: Math.round(15 * panel.textScale) }
        Repeater {
            model: [["−10", -10], ["−", -1]]
            Text {
                required property var modelData
                text: modelData[0]; color: Theme.sky; font.family: Theme.font
                font.pixelSize: Math.round(15 * panel.textScale)
                MouseArea { anchors.fill: parent; anchors.margins: -5; cursorShape: Qt.PointingHandCursor
                            onClicked: st.changed(Math.max(0, st.value + modelData[1])) }
            }
        }
        Text { text: st.value; color: Theme.text; font.family: Theme.font; font.bold: true
               font.pixelSize: Math.round(16 * panel.textScale); horizontalAlignment: Text.AlignHCenter
               Layout.preferredWidth: 44 }
        Repeater {
            model: [["+", 1], ["+10", 10]]
            Text {
                required property var modelData
                text: modelData[0]; color: Theme.sky; font.family: Theme.font
                font.pixelSize: Math.round(15 * panel.textScale)
                MouseArea { anchors.fill: parent; anchors.margins: -5; cursorShape: Qt.PointingHandCursor
                            onClicked: st.changed(Math.min(9999, st.value + modelData[1])) }
            }
        }
    }

    ColumnLayout {
        id: col
        x: 14; y: 12
        width: parent.width - 28
        spacing: 10

        Text { text: "Daily limits · " + (Anki.state && Anki.state.activeDeck ? Anki.state.activeDeck : "")
               color: Theme.subtext0; font.family: Theme.font; font.bold: true
               font.pixelSize: Math.round(14 * panel.textScale); elide: Text.ElideRight; Layout.fillWidth: true }
        Stepper { Layout.fillWidth: true; label: "New cards / day"; value: panel.newPerDay
                  onChanged: (v) => { panel.newPerDay = v; panel.edited = true; } }
        Stepper { Layout.fillWidth: true; label: "Reviews / day"; value: panel.reviewsPerDay
                  onChanged: (v) => { panel.reviewsPerDay = v; panel.edited = true; } }
        Text {
            Layout.fillWidth: true
            visible: !!panel.limits && panel.limits.fromNix
            wrapMode: Text.Wrap
            text: "newPerDay is also set in your Nix config; that value comes back when the bar restarts."
            color: Theme.peach; font.family: Theme.font; font.pixelSize: Math.round(13 * panel.textScale)
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 16
            Text { text: "cancel"; color: Theme.overlay0; font.family: Theme.font
                   font.pixelSize: Math.round(14 * panel.textScale)
                   MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor
                               onClicked: panel.closed() } }
            Text { text: "save"; color: Theme.green; font.family: Theme.font; font.bold: true
                   font.pixelSize: Math.round(14 * panel.textScale)
                   MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor
                               onClicked: { Anki.setLimits(panel.newPerDay, panel.reviewsPerDay); panel.edited = false; panel.closed(); } } }
        }
    }
}
