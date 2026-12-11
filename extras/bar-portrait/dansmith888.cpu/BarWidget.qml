import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Ui
import "Model.js" as Model

// CPU: the pill in the bar, and the host for the panel.
//
// This is the manifest entry point. It owns nothing but the pill and the IPC
// target; all state lives in Panel.qml, loaded here and read through
// panelLoader.item. The shell routes on this shape — Bar.findPanelWidget
// looks for open/close/opened on the widget mounted in the bar slot — so the
// pill must be the thing the bar sees.
BarWidget {
  id: root
  // Hidden on a portrait screen: too narrow for the right-hand info.
  readonly property bool onPortrait: { var w = root.QsWindow.window; return !!(w && w.screen && w.screen.height > w.screen.width) }
  moduleName: "dansmith888.cpu"

  readonly property var panel: panelLoader.item

  // One source of truth for the mark, so the pill and the width it reserves
  // can never drift apart.
  readonly property string markGlyph: "󰍛"
  // Middle-click lands in btop. -or-focus-tui reuses an existing btop window
  // instead of stacking up terminals.
  readonly property var btopCommand: ["omarchy-launch-or-focus-tui", "btop"]

  // Mirrors of the panel's state, so the pill has nothing to compute.
  readonly property bool devicePresent: panel ? panel.devicePresent === true : false
  readonly property bool showIcon: panel ? panel.showIcon === true : true
  readonly property string readings: panel ? panel.barText : ""
  readonly property string tierColor: panel ? panel.tierColor : ""
  // ---- Local addition (gijux9x): water-cooling (AIO) fan speed.
  property int aioFan: -1
  property int aioPump: -1
  property int aioCoolantTenths: -1
  readonly property string fanGlyph: "󰈐"
  readonly property string ramGlyph: "󰘚"
  readonly property string ramText: panel && panel.memUsedPct !== null && panel.memUsedPct !== undefined
    ? root.ramGlyph + " " + Model.pct(panel.memUsedPct) : ""
  readonly property string aioText: root.aioFan >= 0 ? root.fanGlyph + " " + root.aioFan : ""
  // Same digit count as the live reading, so the reserve only resets when it gains/loses a digit.
  readonly property string aioWidest: root.aioText.replace(/[0-9]/g, "0")

  Process {
    id: aioReader
    command: [root.pluginDir + "aio-status.sh"]
    stdout: StdioCollector {
      onStreamFinished: {
        var p = String(text).trim().split(/\s+/)
        var n = function(i) { var v = parseInt(p[i], 10); return isNaN(v) ? -1 : v }
        root.aioFan = n(0)
        root.aioPump = n(1)
        root.aioCoolantTenths = n(2)
      }
    }
  }
  Timer {
    interval: 2000
    running: true
    repeat: true
    triggeredOnStart: true
    onTriggered: if (!aioReader.running) aioReader.running = true
  }
  readonly property string pluginDir: Qt.resolvedUrl(".").toString().replace("file://", "")

  readonly property string pillText: {
    if (!root.devicePresent) return ""
    var r = root.readings
    if (root.aioText !== "") r = r === "" ? root.aioText : r + " " + root.aioText
    if (root.ramText !== "") r = r === "" ? root.ramText : r + " " + root.ramText
    if (!root.showIcon) return r
    return r === "" ? root.markGlyph : root.markGlyph + " " + r
  }
  // Widest form of the current pill, used only to reserve a stable width.
  readonly property string widestPill: {
    if (!root.devicePresent) return ""
    var w = panel ? panel.barWidest : ""
    if (root.aioWidest !== "") w = w === "" ? root.aioWidest : w + " " + root.aioWidest
    if (root.ramText !== "") w = w === "" ? root.ramGlyph + " 100%" : w + " " + root.ramGlyph + " 100%"
    if (!root.showIcon) return w
    return w === "" ? root.markGlyph : root.markGlyph + " " + w
  }

  readonly property string tooltip: {
    if (!panel) return "CPU"
    var top = panel.topProcs && panel.topProcs.length > 0 ? panel.topProcs[0] : null
    return Model.tooltip(panel.shortModel, [
      ["Load", panel.usageText],
      ["Memory", panel.memUsedGiB !== null ? panel.vramLikeMemoryText : ""],
      ["Temperature", panel.headlineTemp !== null ? panel.tempText : ""],
      ["Clock", panel.freqMhz !== null ? panel.clockText : ""],
      ["Power", panel.powerEnabled ? panel.powerText : ""],
      ["Water fan", root.aioFan >= 0 ? root.aioFan + " RPM" : ""],
      ["Pump", root.aioPump >= 0 ? root.aioPump + " RPM" : ""],
      ["Coolant", root.aioCoolantTenths >= 0 ? (root.aioCoolantTenths / 10).toFixed(1) + "\u00b0C" : ""],
      ["Load average", panel.loadAvgText],
      ["Cores", panel.coreSummary],
      ["Busiest", top ? top.name + "  " + Model.pctSmall(top.cpu) : ""]
    ])
  }

  // ---- Panel lifecycle contract (shell.summon/hide/toggle routing).
  readonly property bool opened: panel ? panel.opened === true : false
  readonly property bool popoutSwitchClosing: panel ? panel.popoutSwitchClosing === true : false

  function open() { if (panel) panel.open() }
  function close() { if (panel) panel.close() }
  function togglePanel() { if (panel) panel.toggle() }
  function closeForPopoutSwitch() { if (panel) panel.closeForPopoutSwitch() }
  function refresh() { if (panel) panel.refresh() }

  function injectPanel() {
    var target = panelLoader.item
    if (!target) return
    if ("bar" in target) target.bar = root.bar
    if ("settings" in target) target.settings = root.settings
    if ("anchorItem" in target) target.anchorItem = button
    if ("hostWidget" in target) target.hostWidget = root
  }

  // Hidden, not removed, when there is nothing to show: the slot stays in
  // shell.json and the pill reappears on its own.
  visible: root.devicePresent && !onPortrait
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  onBarChanged: injectPanel()
  onSettingsChanged: injectPanel()

  Loader {
    id: panelLoader
    active: true
    source: Qt.resolvedUrl("Panel.qml")
    visible: false
    onLoaded: {
      root.injectPanel()
      Qt.callLater(root.injectPanel)
    }
  }

  // Single IPC target for the plugin; Panel.qml sets manageIpc: false.
  //   omarchy-shell shell toggle dansmith888.cpu
  IpcHandler {
    target: "dansmith888.cpu"

    function open(): void { root.open() }
    function close(): void { root.close() }
    function show(): void { root.open() }
    function hide(): void { root.close() }
    function toggle(): void { root.togglePanel() }
    function refresh(): void { root.broadcast("refresh") }
  }

  // Reserving a width keeps the pill — and everything beside it in the bar —
  // still as digits come and go. Reserving the *theoretical* widest form
  // ("100% 100°") buys that with a permanent gap of two or three characters,
  // which is worse than the fidget it fixes. So reserve what the pill has
  // actually needed: grow to fit, never shrink. In practice it settles within
  // a few polls at the width of the readings this machine really produces,
  // and only a genuinely new maximum ever moves it.
  //
  // widestPill changes only when the configuration does (a field toggled, a
  // sensor appearing), which is exactly when the reserve should start over.
  property real reservedWidth: 0
  onWidestPillChanged: reservedWidth = 0

  TextMetrics {
    id: pillMetrics
    font.family: root.bar ? root.bar.fontFamily : Style.font.family
    font.pixelSize: Style.font.body
    text: root.pillText
    onWidthChanged: if (width > root.reservedWidth) root.reservedWidth = width
  }

  // WidgetButton, not BarIconButton: the latter is glyph-only and clips text.
  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.pillText
    // Tighter than the 8.5 default: the reserved slot already carries a
    // little slack, and the default margin on top of it left a visibly
    // wider gap here than between the bar's other widgets.
    horizontalMargin: 5
    hasVisualContent: text !== ""
    tooltipText: root.tooltip
    // The load bands recolour the whole pill; "" leaves the bar's own colour.
    foreground: root.tierColor !== ""
      ? root.tierColor
      : (root.bar ? root.bar.barForeground : Color.foreground)

    // The label stays centred in the reserved slot. pillMetrics is in the
    // max so a reading can never be clipped by a stale reserve.
    // A pinned width from the LAYOUT section overrides the reserve.
    fixedWidth: (panel && panel.pillWidth > 0)
      ? panel.pillWidth
      : (pillMetrics.width > 0
          ? Math.max(root.reservedWidth, pillMetrics.width, labelWidth) + scaledHorizontalMargin * 2
          : -1)

    onPressed: function(b) {
      // Middle-click drops straight into btop, focusing an existing window
      // rather than piling up terminals.
      if (b === Qt.MiddleButton) Quickshell.execDetached(root.btopCommand)
      else root.togglePanel()
    }
  }
}
