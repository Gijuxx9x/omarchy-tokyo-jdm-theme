// Neon Glass : ecran de verrouillage du theme « Tokto JDM Style Theme » (Neon x City Pop).
// Fond net (capture Wallpaper Engine = fond Omarchy), heure geante, pilule en verre liquide
// (flou du fond + voile violet nuit) cerclee du degrade violet -> cyan des fenetres.
// Design perso pour le plugin lock-explorer : id « my-neonglass ».
// Revenir a l'ancien : omarchy-shell lock setDesign island
import QtQuick
import QtQuick.Effects
import QtQuick.Window
import Quickshell
import qs.Commons
import qs.Commons as Commons
import "../plugins/io.github.sirjul1337.lock-explorer/designs"

DesignBase {
  id: lock
  inputItem: field.input
  chromeRadius: 20
  shakeOnFail: false

  // Couleurs : tout vient du theme, sauf le violet du degrade (absent de la palette du shell).
  readonly property color neonViolet: "#8a5cff"
  readonly property color neonCyan: Commons.Color.accent
  readonly property color neonPink: "#ff3e8a"
  readonly property color peach: "#ffa36c"
  readonly property color cream: Commons.Color.lock.text
  readonly property real u: Math.max(0.6, height / 900)   // echelle : 1 sur un ecran de 900 px de haut

  // Fond : d'abord le fond Omarchy (secours), puis par-dessus l'image fixe du fond
  // Wallpaper Engine de CET ecran (~/.config/wallpaperengine/lock/<ECRAN>.png,
  // tenue a jour par wallpaperengine-lock-sync) : on verrouille « sur place ».
  Item {
    id: wall
    anchors.fill: parent

    Wallpaper {
      anchors.fill: parent
      lock: lock
      blur: 0.0
      dim: 0.06
      vignette: false
    }
    Image {
      anchors.fill: parent
      source: lock.loadBackground && Screen.name.length > 0
        ? "file://" + Quickshell.env("HOME") + "/.config/wallpaperengine/lock/" + encodeURIComponent(Screen.name) + ".png"
        : ""
      fillMode: Image.PreserveAspectCrop
      asynchronous: true
      cache: true
      sourceSize.width: width
      sourceSize.height: height
      visible: status === Image.Ready
    }
    Rectangle {
      anchors.fill: parent
      gradient: Gradient {
        GradientStop { position: 0.0; color: Qt.rgba(0.04, 0.02, 0.10, 0.50) }
        GradientStop { position: 0.45; color: Qt.rgba(0.04, 0.02, 0.10, 0.08) }
        GradientStop { position: 1.0; color: Qt.rgba(0.04, 0.02, 0.10, 0.46) }
      }
    }
  }

  MouseArea {
    anchors.fill: parent
    hoverEnabled: true
    onClicked: { lock.wakeRequested(); lock.forcePasswordFocus() }
    onPositionChanged: lock.wakeRequested()
  }

  // ---- Heure geante + date -------------------------------------------------
  Column {
    id: timeBlock
    // En haut a gauche, dans le ciel : les voitures et personnages des fonds sont au centre / a droite.
    x: Math.round(parent.width * 0.055)
    y: Math.round(parent.height * 0.075)
    spacing: Math.round(2 * lock.u)

    Text {
      text: lock.clock("HH:mm")
      textFormat: Text.PlainText
      color: lock.cream
      font.family: Style.font.family
      font.pixelSize: Math.round(lock.height * 0.2)
      font.weight: Font.Bold
      font.letterSpacing: Math.round(-4 * lock.u)
      layer.enabled: true
      layer.effect: MultiEffect { shadowEnabled: true; shadowColor: Qt.rgba(0.03, 0.01, 0.08, 0.6); shadowBlur: 0.7; shadowVerticalOffset: 3 }
    }

    Row {
      x: Math.round(8 * lock.u)
      spacing: Math.round(14 * lock.u)
      visible: !lock.hideTime

      Text {
        anchors.verticalCenter: parent.verticalCenter
        text: lock.date("dddd").toUpperCase()
        textFormat: Text.PlainText
        color: lock.withAlpha(lock.cream, 0.92)
        font.family: Style.font.family
        font.pixelSize: Math.round(17 * lock.u)
        font.weight: Font.DemiBold
        font.letterSpacing: Math.round(6 * lock.u)
      }
      Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        width: Math.round(6 * lock.u); height: width; radius: width / 2
        color: lock.peach
      }
      Text {
        anchors.verticalCenter: parent.verticalCenter
        text: lock.date("d MMMM").toUpperCase()
        textFormat: Text.PlainText
        color: lock.withAlpha(lock.cream, 0.92)
        font.family: Style.font.family
        font.pixelSize: Math.round(17 * lock.u)
        font.weight: Font.DemiBold
        font.letterSpacing: Math.round(6 * lock.u)
      }
      Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        width: Math.round(150 * lock.u); height: 2; radius: 1
        gradient: Gradient {
          orientation: Gradient.Horizontal
          GradientStop { position: 0.0; color: lock.neonViolet }
          GradientStop { position: 0.55; color: lock.neonCyan }
          GradientStop { position: 1.0; color: lock.withAlpha(lock.neonCyan, 0.0) }
        }
      }
    }
  }

  // ---- Signature JDM Neon (OMARCHY LP 770-4 // SVJ) ------------------------
  Column {
    id: jdmBadge
    anchors.horizontalCenter: parent.horizontalCenter
    anchors.bottom: glass.top
    anchors.bottomMargin: Math.round(18 * lock.u)
    spacing: Math.round(6 * lock.u)
    layer.enabled: true
    layer.effect: MultiEffect {
      shadowEnabled: true
      shadowColor: Qt.rgba(0.03, 0.01, 0.08, 0.85)
      shadowBlur: 0.85
      shadowVerticalOffset: 2
    }

    Row {
      anchors.horizontalCenter: parent.horizontalCenter
      spacing: Math.round(10 * lock.u)

      Text {
        text: "OMARCHY"
        textFormat: Text.PlainText
        color: lock.cream
        font.family: Style.font.family
        font.pixelSize: Math.round(20 * lock.u)
        font.weight: Font.Bold
        font.letterSpacing: Math.round(6 * lock.u)
      }
      Text {
        text: "LP 770-4"
        textFormat: Text.PlainText
        color: lock.neonCyan
        font.family: Style.font.family
        font.pixelSize: Math.round(20 * lock.u)
        font.weight: Font.Bold
        font.letterSpacing: Math.round(6 * lock.u)
      }
      Text {
        text: "//"
        textFormat: Text.PlainText
        color: lock.neonViolet
        font.family: Style.font.family
        font.pixelSize: Math.round(18 * lock.u)
        font.weight: Font.Bold
        font.letterSpacing: Math.round(3 * lock.u)
        anchors.verticalCenter: parent.verticalCenter
      }
      Text {
        text: "SVJ"
        textFormat: Text.PlainText
        color: lock.neonPink
        font.family: Style.font.family
        font.pixelSize: Math.round(20 * lock.u)
        font.weight: Font.Bold
        font.letterSpacing: Math.round(6 * lock.u)
      }
    }

    Text {
      anchors.horizontalCenter: parent.horizontalCenter
      text: "東京ミッドナイト · 深夜高速"
      textFormat: Text.PlainText
      color: lock.withAlpha(lock.peach, 0.94)
      font.family: "Noto Sans CJK JP"
      font.pixelSize: Math.round(13 * lock.u)
      font.weight: Font.Medium
      font.letterSpacing: Math.round(6 * lock.u)
    }

    Rectangle {
      anchors.horizontalCenter: parent.horizontalCenter
      width: Math.round(280 * lock.u)
      height: 1.5
      radius: 1
      gradient: Gradient {
        orientation: Gradient.Horizontal
        GradientStop { position: 0.0; color: lock.withAlpha(lock.neonViolet, 0.0) }
        GradientStop { position: 0.2; color: lock.neonViolet }
        GradientStop { position: 0.5; color: lock.neonCyan }
        GradientStop { position: 0.8; color: lock.neonPink }
        GradientStop { position: 1.0; color: lock.withAlpha(lock.neonPink, 0.0) }
      }
    }
  }

  // ---- Pilule en verre liquide ---------------------------------------------
  Item {
    id: glass
    width: row.implicitWidth + 36
    height: 68
    anchors.horizontalCenter: parent.horizontalCenter
    anchors.bottom: parent.bottom
    anchors.bottomMargin: Math.round(parent.height * 0.1)

    // Le fond d'ecran, pris juste derriere la pilule puis floute : c'est le « verre ».
    ShaderEffectSource {
      id: behind
      anchors.fill: parent
      sourceItem: wall
      sourceRect: Qt.rect(glass.x, glass.y, glass.width, glass.height)
      visible: false
    }
    Rectangle {
      id: pillMask
      anchors.fill: parent
      radius: height / 2
      color: "white"
      visible: false
      layer.enabled: true
    }
    MultiEffect {
      anchors.fill: parent
      source: behind
      autoPaddingEnabled: false
      blurEnabled: true
      blur: 1.0
      blurMax: 48
      saturation: 0.25
      brightness: 0.04
      maskEnabled: true
      maskSource: pillMask
    }
    // Voile violet nuit + reflet clair en haut du verre.
    Rectangle {
      anchors.fill: parent
      radius: height / 2
      gradient: Gradient {
        GradientStop { position: 0.0; color: lock.withAlpha(lock.cream, 0.10) }
        GradientStop { position: 0.45; color: lock.withAlpha(Commons.Color.background, 0.34) }
        GradientStop { position: 1.0; color: lock.withAlpha(Commons.Color.background, 0.46) }
      }
    }
    // Lisere degrade violet -> cyan (corail en cas d'erreur), sans halo.
    Canvas {
      id: rim
      anchors.fill: parent
      property color a: lock.errorState ? Commons.Color.lock.textError : lock.neonViolet
      property color b: lock.errorState ? Commons.Color.lock.textError : lock.neonCyan
      onAChanged: requestPaint()
      onBChanged: requestPaint()
      onWidthChanged: requestPaint()
      onPaint: {
        var ctx = getContext("2d")
        ctx.reset()
        var lw = 1.5, r = height / 2 - lw / 2
        var c = lock.errorState ? Commons.Color.lock.textError : lock.neonPink
        var g = ctx.createLinearGradient(0, height, width, 0)
        g.addColorStop(0, Qt.rgba(a.r, a.g, a.b, 0.95))
        g.addColorStop(0.55, Qt.rgba(b.r, b.g, b.b, 0.95))
        g.addColorStop(1, Qt.rgba(c.r, c.g, c.b, 0.95))
        ctx.strokeStyle = g
        ctx.lineWidth = lw
        ctx.beginPath()
        ctx.moveTo(lw / 2 + r, lw / 2)
        ctx.lineTo(width - lw / 2 - r, lw / 2)
        ctx.arc(width - lw / 2 - r, height / 2, r, -Math.PI / 2, Math.PI / 2, false)
        ctx.lineTo(lw / 2 + r, height - lw / 2)
        ctx.arc(lw / 2 + r, height / 2, r, Math.PI / 2, Math.PI * 1.5, false)
        ctx.closePath()
        ctx.stroke()
      }
    }

    Row {
      id: row
      anchors.centerIn: parent
      spacing: 14

      Avatar {
        lock: lock
        width: 42
        fontSize: Style.font.heading
        anchors.verticalCenter: parent.verticalCenter
        fillColor: lock.neonViolet
        textColor: lock.cream
        shadow: false
      }

      PasswordField {
        id: field
        lock: lock
        anchors.verticalCenter: parent.verticalCenter
        width: 320
        height: 42
        radius: 21
        outlineThickness: 1
        showLockGlyph: false
        shakeOnFail: false
        textAlignment: TextInput.AlignLeft
        placeholder: lock.greeting() + ", " + lock.displayName
        color: lock.withAlpha(Commons.Color.background, 0.38)
        mutedColor: lock.withAlpha(lock.cream, 0.7)
      }
    }
  }

  Text {
    anchors.top: glass.bottom
    anchors.topMargin: 14
    anchors.horizontalCenter: parent.horizontalCenter
    opacity: lock.snapshotMode ? 0 : 1
    text: lock.errorState ? lock.failureMessage
      : (lock.authenticatingPassword ? lock.tr("Checking…")
      : (lock.fingerprintConfigured ? lock.fingerprintHint(lock.tr("󰆠  Touch sensor or type password")) : "󰌾  " + lock.hostName))
    textFormat: Text.PlainText
    color: lock.errorState ? Commons.Color.lock.textError : lock.withAlpha(lock.cream, 0.7)
    font.family: Style.font.family
    font.pixelSize: Style.font.bodySmall
    font.letterSpacing: 3
  }
}
