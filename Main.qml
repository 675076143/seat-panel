pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC
import QtQuick.Layouts
import org.kde.kirigami as K

K.AbstractApplicationWindow {
    id: win
    required property var backend
    readonly property var dataModel: backend?.state ?? ({})
    readonly property bool ready: dataModel.owner !== undefined
    readonly property int owner: ready ? dataModel.owner : 0
    readonly property var names: ready ? dataModel.names : ["Robin", "Ruby"]
    readonly property int gap: K.Units.largeSpacing
    readonly property bool narrow: width < K.Units.gridUnit * 40
    readonly property color accent: K.Theme.highlightColor
    readonly property color muted: Qt.tint(surface, Qt.alpha(K.Theme.textColor, 0.68))
    readonly property color surface: K.Theme.backgroundColor
    readonly property color positive: Qt.tint(K.Theme.positiveTextColor, Qt.alpha(K.Theme.textColor, 0.32))
    readonly property color strongAccent: Qt.tint(accent, Qt.alpha(K.Theme.textColor, 0.25))
    readonly property color line: Qt.alpha(K.Theme.textColor, 0.13)
    property bool dragging: false
    property int destination: -1
    property int filterIndex: 0

    title: "席位控制台"
    visible: true
    width: Math.min(Screen.desktopAvailableWidth * 0.92, K.Units.gridUnit * 55)
    height: Math.min(Screen.desktopAvailableHeight * 0.9, K.Units.gridUnit * 44)
    minimumWidth: 380
    minimumHeight: 470
    onClosing: event => {
        if (backend.busy) {
            event.accepted = false
            showPassiveNotification("正在切换，请稍候再关闭")
        }
    }
    Connections {
        target: win.backend
        function onMessage(text) { win.showPassiveNotification(text, 4500) }
    }

    function requestTransfer(target) {
        if (!ready || backend.busy || target === owner || confirm.visible)
            return
        confirm.targetSeat = target
        confirm.open()
    }
    function inspect(key, name) {
        info.deviceKey = key
        info.title = name
        info.open()
    }
    function iconFor(device) {
        switch (device.kind) {
        case "pad": return "input-gamepad"
        case "screen": return "video-display"
        case "hub": return "network-wired"
        case "input": return /mouse|basilisk/i.test(device.name) ? "input-mouse" : "input-keyboard"
        default: return "drive-removable-media-usb"
        }
    }
    function filtered(seat) {
        if (!ready) return []
        return dataModel.rows.filter(d => d.seat === "seat" + seat && (
            filterIndex === 3 || (filterIndex === 1 && d.kind === "pad") ||
            (filterIndex === 2 && d.kind === "screen") ||
            (filterIndex === 0 && (["pad","input"].includes(d.kind) || (d.kind === "screen" && d.active)))))
    }

    component Subtext: QQC.Label {
        color: Qt.tint(win.surface, Qt.alpha(K.Theme.textColor, 0.72))
        font: K.Theme.smallFont
        textFormat: Text.PlainText
        elide: Text.ElideRight
    }
    component Tile: Rectangle {
        radius: K.Units.cornerRadius * 2
        color: win.surface
        border.color: win.line
    }
    component IconBox: Rectangle {
        required property string symbol
        property color tint: win.strongAccent
        implicitWidth: K.Units.gridUnit * 2
        implicitHeight: implicitWidth
        color: Qt.alpha(tint, 0.13)
        radius: K.Units.cornerRadius * 2
        K.Icon {
            anchors.centerIn: parent
            width: parent.width * 0.6
            height: width
            source: parent.symbol
            fallback: "input-gaming"
            isMask: true
            color: parent.tint
        }
    }

    Rectangle {
        anchors.fill: parent
        color: Qt.tint(win.surface, Qt.alpha(K.Theme.textColor, 0.045))
    }
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: win.narrow ? win.gap : win.gap * 2
        spacing: win.gap
        RowLayout {
            spacing: win.gap
            K.Heading { text: "席位控制台"; level: 1; font.bold: true; Layout.fillWidth: true }
            Subtext { visible: !win.narrow; text: "自动刷新   " + (win.backend?.updated ?? "") }
            QQC.ToolButton {
                icon.name: "view-refresh"
                text: "刷新"
                display: QQC.AbstractButton.IconOnly
                onClicked: win.backend.refresh()
                QQC.ToolTip.visible: hovered
                QQC.ToolTip.text: text
            }
            QQC.Button {
                objectName: "history"
                icon.name: "view-history"
                text: "连接记录"
                onClicked: win.inspect("", "连接记录 · 本次打开以来")
            }
        }
        Tile {
            Layout.fillWidth: true
            implicitHeight: banner.implicitHeight + 3 * win.gap
            color: Qt.tint(win.surface, Qt.alpha(win.accent, 0.09))
            border.color: Qt.alpha(win.accent, 0.35)
            DropArea {
                anchors.fill: parent
                keys: ["8bitdo"]
                enabled: win.narrow && win.dragging
                onEntered: win.destination = 1 - win.owner
                onExited: win.destination = -1
                onDropped: drop => {
                    drop.acceptProposedAction()
                    win.requestTransfer(1 - win.owner)
                }
            }
            RowLayout {
                id: banner
                objectName: "banner"
                anchors.fill: parent
                anchors.margins: 1.5 * win.gap
                spacing: win.gap
                IconBox { symbol: "input-gamepad"; visible: !win.narrow; implicitWidth: 2.5 * K.Units.gridUnit }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: K.Units.smallSpacing
                    K.Heading {
                        level: 3
                        Layout.fillWidth: true
                        text: win.dragging && win.narrow ? "松开切换给 " + win.names[1-win.owner] :
                            "八位堂 USB   →   " + win.names[win.owner]
                        elide: Text.ElideRight
                    }
                    Subtext {
                        Layout.fillWidth: true
                        text: !win.ready ? "读取中…" : win.dataModel.mismatch ? "设备和分配的席位不一致，请查看详情" :
                            !win.dataModel.attached ? "接收器未接入，选择将在接入时生效" :
                            win.narrow ? "拖到这里可切换席位" : "将八位堂拖到另一席位，或使用右侧按钮。重启后归 Robin。"
                        wrapMode: Text.Wrap
                    }
                }
                QQC.Button {
                    objectName: "transfer"
                    text: win.backend?.busy ? "切换中…" : "切换给 " + win.names[1-win.owner]
                    icon.name: win.narrow ? "" : "object-flip-horizontal"
                    highlighted: true
                    enabled: win.ready && !win.backend?.busy
                    onClicked: win.requestTransfer(1-win.owner)
                }
            }
        }
        QQC.TabBar {
            Layout.fillWidth: true
            objectName: "filters"
            onCurrentIndexChanged: win.filterIndex = currentIndex
            Repeater {
                model: ["常用设备","手柄","显示器","全部设备"]
                QQC.TabButton { required property string modelData; text: modelData }
            }
        }
        QQC.ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            QQC.ScrollBar.horizontal.policy: QQC.ScrollBar.AlwaysOff
            GridLayout {
                width: scroll.availableWidth
                columns: win.narrow ? 1 : 2
                columnSpacing: win.gap
                rowSpacing: win.gap
                Repeater {
                    model: 2
                    delegate: Tile {
                        id: seat
                        required property int index
                        readonly property var units: win.filtered(index)
                        readonly property bool candidate: win.dragging && index !== win.owner
                        readonly property bool targeted: candidate && win.destination === index
                        readonly property color tone: index === 0 ? win.strongAccent : win.positive
                        objectName: "seat" + index
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        Layout.fillHeight: true
                        Layout.minimumHeight: Math.max(stack.implicitHeight + win.gap * 2,
                            win.narrow ? 0 : scroll.availableHeight)
                        border.color: candidate ? win.accent : win.line
                        border.width: candidate ? 2 : 1
                        color: targeted ? Qt.tint(win.surface,Qt.alpha(win.accent,0.17)) : win.surface
                        ColumnLayout {
                            id: stack
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.margins: win.gap
                            spacing: 0
                            RowLayout {
                                Layout.fillWidth: true
                                Layout.margins: win.gap
                                spacing: win.gap
                                IconBox { symbol: seat.index === 0 ? "computer" : "user-identity"; tint: seat.tone }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: K.Units.smallSpacing
                                    RowLayout {
                                        K.Heading { level: 2; font.bold: true; text: win.names[seat.index] }
                                        Subtext { text: "seat" + seat.index }
                                    }
                                    Subtext {
                                        Layout.fillWidth: true
                                        text: win.ready ? win.dataModel.sessions[seat.index] : "读取中…"
                                    }
                                }
                                QQC.Label {
                                    color: seat.candidate ? win.accent : K.Theme.textColor
                                    text: seat.candidate ? (seat.targeted ? "松开以切换" : "拖到此处") : seat.units.length + " 台设备"
                                }
                            }
                            K.Separator { Layout.fillWidth: true }
                            Repeater {
                                model: seat.units
                                delegate: QQC.ItemDelegate {
                                    id: row
                                    required property var modelData
                                    readonly property bool movable: !!modelData.um && seat.index === win.owner && !win.backend?.busy
                                    objectName: "device-" + modelData.key
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                    padding: win.gap
                                    verticalPadding: 1.4 * win.gap
                                    hoverEnabled: true
                                    background: Rectangle {
                                        radius: K.Units.cornerRadius
                                        color: row.down || row.visualFocus || row.hovered || grip.containsMouse
                                            ? Qt.alpha(win.accent, 0.16) : row.movable ? Qt.alpha(win.accent,0.07) : "transparent"
                                        border.color: row.visualFocus ? win.accent : "transparent"
                                    }
                                    Accessible.name: modelData.name + " " + modelData.status
                                    onClicked: win.inspect(modelData.key, modelData.name)
                                    contentItem: RowLayout {
                                        spacing: win.gap
                                        K.Icon {
                                            source: win.iconFor(row.modelData)
                                            fallback: "input-gaming"
                                            isMask: true
                                            color: row.movable ? win.strongAccent : K.Theme.textColor
                                            implicitWidth: K.Units.iconSizes.smallMedium
                                            implicitHeight: implicitWidth
                                        }
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            Layout.preferredWidth: 1
                                            spacing: K.Units.smallSpacing
                                            QQC.Label {
                                                Layout.fillWidth: true
                                                text: row.modelData.name
                                                textFormat: Text.PlainText
                                                font.bold: row.modelData.kind === "pad"
                                                elide: Text.ElideRight
                                            }
                                            Subtext { Layout.fillWidth: true; text: row.modelData.detail }
                                        }
                                        Subtext {
                                            text: row.modelData.status
                                            color: row.modelData.active ? win.positive :
                                                row.modelData.status === "席位不一致" ? K.Theme.neutralTextColor : win.muted
                                        }
                                        K.Icon {
                                            source: row.movable ? "drag-surface" : "arrow-right"
                                            fallback: "go-next"
                                            implicitWidth: K.Units.iconSizes.small
                                            implicitHeight: implicitWidth
                                            isMask: true
                                            color: row.movable ? win.strongAccent : win.muted
                                        }
                                    }
                                    MouseArea {
                                        id: grip
                                        anchors.fill: parent
                                        enabled: row.movable
                                        cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                                        preventStealing: true
                                        hoverEnabled: true
                                        QQC.ToolTip.visible: containsMouse && !pressed
                                        QQC.ToolTip.delay: K.Units.toolTipDelay
                                        QQC.ToolTip.text: "拖动切换全部八位堂手柄，单击查看详情"
                                        property point origin
                                        property bool moved: false
                                        onPressed: mouse => { moved = false; origin = Qt.point(mouse.x,mouse.y) }
                                        onPositionChanged: mouse => {
                                            if (!pressed || (moved && !win.dragging) || (!win.dragging && Math.hypot(mouse.x-origin.x,mouse.y-origin.y) < win.backend.dragDistance)) return
                                            moved = true
                                            let pt = mapToItem(ghost.parent,mouse.x,mouse.y)
                                            ghost.x = pt.x - ghost.width/2
                                            ghost.y = pt.y - ghost.height/2
                                            win.dragging = true
                                        }
                                        onReleased: mouse => {
                                            if (win.dragging) {
                                                ghost.Drag.drop()
                                                win.dragging = false
                                                win.destination = -1
                                            } else if (!moved && containsMouse) {
                                                row.clicked()
                                            }
                                        }
                                        onCanceled: win.cancelDrag()
                                        Component.onDestruction: if (pressed) win.cancelDrag()
                                    }
                                }
                            }
                            K.PlaceholderMessage {
                                visible: seat.units.length === 0
                                Layout.fillWidth: true
                                Layout.margins: 2*win.gap
                                icon.name: "computer"
                                text: "暂无此类设备"
                            }
                        }
                        DropArea {
                            anchors.fill: parent
                            enabled: seat.candidate
                            keys: ["8bitdo"]
                            onEntered: win.destination = seat.index
                            onExited: win.destination = -1
                            onDropped: drop => {
                                drop.acceptProposedAction()
                                win.requestTransfer(seat.index)
                            }
                        }
                    }
                }
            }
        }
    }
    function cancelDrag() {
        if (!dragging) return
        ghost.Drag.cancel()
        dragging = false
        destination = -1
    }
    Shortcut { sequence: "Escape"; enabled: win.dragging; onActivated: win.cancelDrag() }
    Tile {
        id: ghost
        visible: win.dragging
        z: 50
        width: ghostLabel.implicitWidth + 4*win.gap
        height: ghostLabel.implicitHeight + 2*win.gap
        color: win.accent
        Drag.active: win.dragging
        Drag.keys: ["8bitdo"]
        Drag.hotSpot.x: width/2
        Drag.hotSpot.y: height/2
        QQC.Label {
            id: ghostLabel
            anchors.centerIn: parent
            text: "八位堂 USB"
            color: K.Theme.highlightedTextColor
            font.bold: true
        }
    }
    QQC.Dialog {
        id: confirm
        objectName: "confirm"
        property int targetSeat: 0
        anchors.centerIn: parent
        width: Math.min(win.width - 4*win.gap, K.Units.gridUnit*24)
        modal: true
        title: "切换给 " + win.names[targetSeat] + "？"
        contentItem: QQC.Label {
            wrapMode: Text.Wrap
            text: "所有八位堂 USB 手柄将转移到目标席位。当前游戏中的八位堂输入会中断，北通保持不变。"
        }
        footer: QQC.DialogButtonBox {
            QQC.Button { text: "取消"; QQC.DialogButtonBox.buttonRole: QQC.DialogButtonBox.RejectRole }
            QQC.Button { text: "确认切换"; QQC.DialogButtonBox.buttonRole: QQC.DialogButtonBox.AcceptRole }
        }
        onAccepted: win.backend.transfer(targetSeat)
    }
    QQC.Dialog {
        id: info
        objectName: "details"
        property string deviceKey: ""
        anchors.centerIn: parent
        width: Math.min(win.width-4*win.gap, K.Units.gridUnit*30)
        height: Math.min(win.height-4*win.gap, K.Units.gridUnit*22)
        modal: true
        standardButtons: QQC.Dialog.Close
        contentItem: QQC.ScrollView {
            QQC.TextArea {
                id: body
                readOnly: true
                selectByMouse: true
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
            }
        }
        onOpened: body.text = win.backend.details(deviceKey)
        onClosed: body.clear()
    }
}
