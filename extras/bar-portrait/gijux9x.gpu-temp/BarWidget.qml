import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Ui

// Live AMD GPU temperature, read from the amdgpu hwmon sensors that Redline uses.
// Left-click opens Redline, middle-click forces a refresh.
BarWidget {
  id: root
  // Hidden on a portrait screen: too narrow for the right-hand info.
  readonly property bool onPortrait: { var w = root.QsWindow.window; return !!(w && w.screen && w.screen.height > w.screen.width) }
  moduleName: "gijux9x.gpu-temp"

  property int edge: -1
  property int junction: -1
  property int mem: -1
  property int fanRpm: -1
  property int fanPct: -1

  readonly property string glyph: "󰢮"
  readonly property string fanGlyph: "󰈐"
  readonly property bool present: edge >= 0
  readonly property color tempColor: edge >= 85 ? "#e05555"
                                   : edge >= 70 ? "#e0a040"
                                   : (root.bar ? root.bar.barForeground : Color.foreground)

  visible: present && !onPortrait
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  function refresh() { if (!reader.running) reader.running = true }

  Process {
    id: reader
    command: [Qt.resolvedUrl("read-temps.sh").toString().replace("file://", "")]
    stdout: StdioCollector {
      onStreamFinished: {
        var parts = String(text).trim().split(/\s+/)
        var n = function(i) { var v = parseInt(parts[i], 10); return isNaN(v) ? -1 : v }
        root.edge = n(0)
        root.junction = n(1)
        root.mem = n(2)
        root.fanRpm = n(3)
        root.fanPct = n(4)
      }
    }
  }

  Timer {
    interval: 2000
    running: true
    repeat: true
    triggeredOnStart: true
    onTriggered: root.refresh()
  }

  TextMetrics {
    id: widest
    font.family: root.bar ? root.bar.fontFamily : Style.font.family
    font.pixelSize: Style.font.body
    // Measure the live text with digits normalised, so width only changes when a digit count does.
    text: (button.text !== "" ? button.text : root.glyph + " 00° " + root.fanGlyph + " 000").replace(/[0-9]/g, "0")
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: !root.present ? ""
          : root.glyph + " " + root.edge + "°"
            + (root.fanRpm >= 0 ? " " + root.fanGlyph + " " + root.fanRpm : "")
    horizontalMargin: 8
    hasVisualContent: text !== ""
    foreground: root.tempColor
    fixedWidth: widest.width > 0 ? widest.width + scaledHorizontalMargin * 2 : -1
    tooltipText: "GPU AMD\nEdge : " + root.edge + " °C"
                 + (root.junction >= 0 ? "\nJunction : " + root.junction + " °C" : "")
                 + (root.mem >= 0 ? "\nVRAM : " + root.mem + " °C" : "")
                 + (root.fanRpm >= 0 ? "\nVentilateur : " + root.fanRpm + " tr/min"
                    + (root.fanPct >= 0 ? " (" + root.fanPct + " %)" : "") : "")
                 + "\n\nClic : ouvrir Redline"

    onPressed: function(b) {
      if (b === Qt.MiddleButton) root.refresh()
      else Quickshell.execDetached(["redline"])
    }
  }
}
