import QtQuick
import QtMultimedia
import CatppuccinBar

// A card's video (e.g. a clip of the sentence), in the Media tab. Loaded by
// CardView through a Loader, so without Qt Multimedia only this file fails
// and the poster is shown instead. Plays when shown; click to pause, replay.
Item {
    id: clip

    property string path
    property string poster
    property real textScale: 1.0

    readonly property bool playing: video.playbackState === MediaPlayer.PlayingState

    Video {
        id: video
        anchors.fill: parent
        source: clip.path ? "file://" + clip.path : ""
        fillMode: VideoOutput.PreserveAspectFit
        autoPlay: true
        onErrorOccurred: (error, message) => console.log("anki-bar: video failed: " + message)
        onPlaybackStateChanged: if (playing) console.log("anki-bar: video playing")
    }

    // The still until the first frame, and again after the end.
    Image {
        anchors.fill: parent
        visible: clip.poster !== "" && video.position === 0
        source: clip.poster ? "file://" + clip.poster : ""
        fillMode: Image.PreserveAspectFit
        asynchronous: true
    }

    Text {
        anchors.centerIn: parent
        visible: !clip.playing
        text: "▶"
        color: Theme.text
        style: Text.Outline
        styleColor: Theme.crust
        font.pixelSize: Math.round(44 * clip.textScale)
    }

    MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onClicked: clip.toggle()
    }

    function toggle() {
        if (playing) { video.pause(); return; }
        if (video.playbackState === MediaPlayer.StoppedState) video.position = 0;
        video.play();
    }
}
