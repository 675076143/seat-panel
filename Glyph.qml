import QtQuick
import org.kde.kirigami as K

// One stroke weight for all sizes and both desktop colour schemes.
Item {
    id: glyph
    required property string kind
    property color ink: K.Theme.textColor
    implicitWidth: 22
    implicitHeight: implicitWidth
    onKindChanged: drawing.requestPaint()
    onInkChanged: drawing.requestPaint()
    Canvas {
        id: drawing
        anchors.centerIn: parent
        width: glyph.width*2
        height: glyph.height*2
        scale: 0.5
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            const c = getContext("2d")
            c.reset()
            c.scale(canvasSize.width / 24, canvasSize.height / 24)
            c.strokeStyle = glyph.ink
            c.fillStyle = glyph.ink
            c.lineWidth = 1.65
            c.lineCap = "round"
            c.lineJoin = "round"
            function dot(x,y,r) { c.beginPath(); c.arc(x,y,r,0,Math.PI*2); c.fill() }
            function stroke(path) { c.beginPath(); c.path=path; c.stroke() }
            switch (glyph.kind) {
            case "pad":
                stroke("M8 6 Q12 7 16 6 Q20 5 21 12 L22 17 Q22 22 17 18 L14.5 15 H9.5 L7 18 Q2 22 2 17 L3 12 Q4 5 8 6 Z M6 10.5 H10 M8 8.5 V12.5")
                dot(16,12,1);dot(18,9.5,1);break
            case "keyboard":
            case "input":
                stroke("M4 5 H20 Q22 5 22 7 V17 Q22 19 20 19 H4 Q2 19 2 17 V7 Q2 5 4 5 Z M8 15.5 H16")
                for(let x=6;x<20;x+=4) { dot(x,9,0.9);dot(x,12,0.9) }
                break
            case "mouse":
                stroke("M5 10 A7 7 0 0 1 19 10 V15 A7 7 0 0 1 5 15 Z M12 7 V10");break
            case "screen":
                stroke("M4 4 H20 Q22 4 22 6 V15 Q22 17 20 17 H4 Q2 17 2 15 V6 Q2 4 4 4 Z M12 17 V21 M8 21 H16");break
            case "audio":
                stroke("M3 16 V12 A9 9 0 0 1 21 12 V16 M3 14 H7 V21 H5 Q3 21 3 19 Z M21 14 H17 V21 H19 Q21 21 21 19 Z");break
            case "hub":
                stroke("M3 13 H21 V20 H3 Z M12 13 V4 M8 4 H16")
                for(let t=7;t<20;t+=5) dot(t,16.5,1)
                break
            case "radio":
                stroke("M3 9 Q12 0 21 9 M6 12 Q12 6 18 12 M9 15 Q12 12 15 15");dot(12,19,1.4);break
            case "drag":
                for(let i=8;i<=16;i+=7) for(let j=6;j<=18;j+=6) dot(i,j,1.6)
                break
            case "history":
                stroke("M3 4 V10 H9 M3 10 A9 9 0 1 1 4 17 M12 7 V12 L16 14");break
            case "swap":
                stroke("M3 8 H20 L16 4 M21 16 H4 L8 20");break
            case "arrow":
                stroke("M4 12 H20 M14 6 L20 12 L14 18");break
            case "refresh":
                stroke("M21 5 V11 H15 M21 11 A9 9 0 1 0 20 16");break
            case "search":
                stroke("M17 10 A7 7 0 1 0 3 10 A7 7 0 1 0 17 10 M15 15 L21 21");break
            default:
                stroke("M12 20 V3 M9 6 L12 3 L15 6 M5 10 V14 L12 17 M19 8 V11 L12 14 M17.5 6 H20.5 V9 H17.5 Z")
                dot(5,9,1.8);dot(12,20,2)
            }
        }
    }
}
