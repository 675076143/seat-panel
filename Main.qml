pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as C
import QtQuick.Layouts
import org.kde.kirigami as K

K.AbstractApplicationWindow {
    id: win
    required property var backend
    readonly property var charge: backend?.charge ?? ({})
    readonly property var snapshot: backend?.state ?? ({})
    readonly property var names: snapshot.names || ["Robin","Ruby"]
    readonly property int owner: snapshot.owner ?? 0
    readonly property bool narrow: width < 820
    readonly property int gap: Math.max(8, K.Units.largeSpacing)
    readonly property color paper: K.Theme.backgroundColor
    readonly property color ink: K.Theme.textColor
    readonly property color muted: Qt.tint(paper, Qt.alpha(ink,0.68))
    readonly property color line: Qt.alpha(ink,0.105)
    readonly property color accent: K.Theme.highlightColor
    readonly property bool dark: paper.hslLightness < 0.5
    readonly property color positive: dark ? "#67dfbc" : "#057658"
    readonly property color warning: dark ? "#f8c977" : "#a45513"
    readonly property color base: Qt.tint(paper,Qt.alpha(ink,dark ? 0.025 : 0.045))
    readonly property color card: Qt.tint(paper,Qt.alpha("white",dark ? 0.028 : 0.78))
    property var moving: null
    readonly property bool dragging: moving !== null
    property int destination: -1
    property int filterIndex: 0
    property int compactSeat: 0
    property string search: ""
    property var shown: snapshot.rows || []
    readonly property var selected: shown.find(r=>r.um) ||
        ({name:"八位堂 USB",key:"@8bitdo",seat:"seat"+owner,um:true})

    readonly property bool observing: visible && visibility !== Window.Minimized
    onObservingChanged: backend?.visibility(observing, info.visible)
    title: "席位控制台"
    visible: true
    width: Math.min(1020,Screen.desktopAvailableWidth*0.93)
    height: Math.min(710,Screen.desktopAvailableHeight*0.91)
    minimumWidth: 380
    minimumHeight: 490
    onClosing: event => {
        if (backend.busy) {
            event.accepted = false
            showPassiveNotification("切换进行中，请先保留或撤回")
        }
    }
    ManageDialog {
        id: manageDialog
        backend: win.backend
        observing: win.observing
        onSteamRequested: { close(); steamDialog.open() }
    }
    SteamDialog { id: steamDialog; backend: win.backend }
    Connections {
        target: win.backend
        function onMessage(text) { win.showPassiveNotification(text,4500) }
        function onTrial(name) {
            keep.device = name
            keep.seconds = 24
            keep.open()
        }
        function onSettled() { keep.close() }
    }

    function tone(index) {
        return index === 0 ? (dark ? "#aaaaff" : "#5148c7") : (dark ? "#63dfd0" : "#007871")
    }
    function detailsOnly(d) { return !d.physical && ["screen","hdmi_audio","headset"].includes(d.kind) }
    function other(d) { return d.seat === "seat0" ? 1 : 0 }
    function ask(d, target) {
        if (!d || backend.busy || target !== other(d) || confirm.visible) return
        if (detailsOnly(d)) {
            inspect(d.key, d.name)
            return
        }
        confirm.device = d
        confirm.targetSeat = target
        confirm.open()
    }
    function inspect(key,name) {
        info.deviceKey = key
        info.title = name
        info.open()
    }
    function filtered(index) {
        const q = search.trim().toLowerCase()
        return shown.filter(r => r.seat === "seat"+index &&
            (!q || (r.name+" "+(r.original || "")+" "+r.detail+" "+r.code+" "+r.status).toLowerCase().includes(q)) &&
            (filterIndex===3 || (filterIndex===0 && (["input","pad","hdmi_audio","headset","usb_audio"].includes(r.kind)
            || (r.kind==="screen" && r.active) )) ||
            (filterIndex===1 && r.kind==="pad") || (filterIndex===2 && r.kind==="screen") ||
            (filterIndex===4 && r.kind==="input")))
    }
    function cancelDrag() {
        if (!moving) return
        ghost.Drag.cancel()
        moving = null
        destination = -1
    }
    function labelFor(d) {
        if (d.um) return "八位堂 USB"
        return d.name
    }
    function shortName(d) {
        if (d.um && d.name.includes("·")) return "八位堂 " + d.name.split("·")[1].trim()
        return d.name
    }

    component TextLine: C.Label {
        textFormat: Text.PlainText
        elide: Text.ElideRight
        color: win.ink
    }
    component Caption: TextLine {
        color: win.muted
        font: K.Theme.smallFont
    }
    component ActionButton: C.AbstractButton {
        id: btn
        property string symbol: ""
        property bool solid: false
        property bool framed: false
        property color tint: win.ink
        property int size: 18
        implicitHeight: 36
        implicitWidth: text ? contents.implicitWidth + 26 : 36
        Accessible.name: text
        hoverEnabled: true
        background: Rectangle {
            radius: 10
            color: btn.solid ? (btn.hovered ? Qt.tint(win.accent,Qt.alpha(win.ink,0.13)) : win.accent)
                : btn.hovered || btn.down ? Qt.alpha(btn.tint,0.11) : btn.framed ? win.card : "transparent"
            border.width: btn.visualFocus ? 2 : 1
            border.color: btn.visualFocus ? win.accent : btn.framed ? win.line : "transparent"
            Behavior on color { ColorAnimation { duration: 110 } }
        }
        contentItem: Item {
            Row {
                id: contents
                anchors.centerIn: parent
                spacing: 7
                Glyph {
                    anchors.verticalCenter: parent.verticalCenter
                    visible: !!btn.symbol
                    kind: btn.symbol
                    ink: btn.solid ? K.Theme.highlightedTextColor : btn.tint
                    implicitWidth: btn.size
                }
                TextLine {
                    anchors.verticalCenter: parent.verticalCenter
                    visible: !!text
                    font.weight: Font.DemiBold
                    text: btn.text
                    color: btn.solid ? K.Theme.highlightedTextColor : btn.tint
                }
            }
        }
        opacity: enabled ? 1 : 0.52
    }
    component Tag: Rectangle {
        id: tag
        required property string title
        required property color tint
        implicitWidth: tagLabel.implicitWidth+18
        implicitHeight: tagLabel.implicitHeight+8
        radius: height/2
        color: Qt.alpha(tint,0.11)
        Caption { id: tagLabel; anchors.centerIn: parent; text: tag.title; color: tag.tint }
    }

    Rectangle { anchors.fill: parent; color: win.base }
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        spacing: 8
        RowLayout {
            spacing: 6
            Rectangle {
                id: filters
                objectName: "filters"
                property int currentIndex: 0
                onCurrentIndexChanged: win.filterIndex = currentIndex
                Layout.fillWidth: win.narrow
                implicitHeight: 40
                implicitWidth: 350
                Layout.minimumWidth: 0
                radius: 12
                color: Qt.alpha(win.ink,0.06)
                Row {
                    anchors.fill: parent
                    anchors.margins: 4
                    Repeater {
                        model: [0,4,1,2,3]
                        C.AbstractButton {
                            id: tab
                            required property int modelData
                            text: ["常用","手柄","显示器","全部","键鼠"][modelData]
                            height: parent.height
                            width: parent.width/5
                            onClicked: filters.currentIndex = modelData
                            readonly property bool chosen: filters.currentIndex === modelData
                            background: Rectangle {
                                radius: 9
                                color: tab.chosen ? win.card : tab.hovered ? win.line : "transparent"
                                border.color: tab.visualFocus ? win.accent : "transparent"
                            }
                            contentItem: TextLine {
                                text: tab.text
                                font.bold: tab.chosen
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                                color: tab.chosen ? win.ink : win.muted
                            }
                        }
                    }
                }
            }
            Item { Layout.fillWidth: true; visible: !win.narrow }
            K.SearchField {
                visible: !win.narrow
                Layout.preferredWidth: 185
                Layout.minimumWidth: 90
                placeholderText: "搜索设备或 USB ID"
                onTextChanged: win.search = text
                onVisibleChanged: if (!visible) clear()
            }
            ActionButton {
                text: "管理"
                objectName: "manageButton"
                onClicked: menu.open()
                C.Menu {
                    id: menu
                    y: parent.height
                    C.MenuItem { objectName: "steamButton"; text: "Steam 游戏共享"; icon.name: "steam"; onTriggered: steamDialog.open() }
                    C.MenuSeparator {}
                    C.MenuItem { text: "音频管理"; icon.name: "audio-volume-high"; onTriggered: manageDialog.showPage(0) }
                    C.MenuItem { text: "显示管理"; icon.name: "video-display"; onTriggered: manageDialog.showPage(1) }
                    C.MenuItem { text: "会话管理"; icon.name: "system-users"; onTriggered: manageDialog.showPage(2) }
                    C.MenuItem { text: "性能监测"; icon.name: "utilities-system-monitor"; onTriggered: manageDialog.showPage(4) }
                    C.MenuItem { text: "故障诊断"; icon.name: "tools-report-bug"; onTriggered: manageDialog.showPage(3) }
                }
            }
            ActionButton {
                visible: !win.narrow
                enabled: !win.backend?.reading && !win.backend?.busy
                symbol: "refresh"; Accessible.name: "刷新"
                onClicked: { win.backend.refresh(); win.backend.readBattery() }
                C.ToolTip.visible: hovered; C.ToolTip.text: "刷新设备与电量 · 上次扫描 " + (win.backend?.updated ?? "")
            }
            ActionButton {
                objectName: "history"; symbol: "history"; Accessible.name: "连接记录"
                onClicked: win.inspect("", "连接记录 · 本次打开以来")
                C.ToolTip.visible: hovered; C.ToolTip.text: "连接记录"
            }
        }
        C.ToolButton {
            objectName: "driverAlert"
            visible: !!win.snapshot.driverAlert
            text: (win.snapshot.driverAlert || "") + "  ·  查看诊断"
            icon.name: "dialog-warning"
            palette.buttonText: win.warning
            onClicked: manageDialog.showPage(3)
        }
        RowLayout {
            visible: win.narrow
            Repeater {
                model: 2
                ActionButton {
                    required property int index
                    Layout.fillWidth: true
                    tint: win.tone(index)
                    framed: index === win.compactSeat
                    text: win.names[index] + "   " + win.filtered(index).length
                    onClicked: win.compactSeat = index
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 18
            Repeater {
                model: 2
                delegate: Rectangle {
                    id: seat
                    required property int index
                    readonly property var units: win.filtered(index)
                    readonly property bool candidate: win.dragging && index === win.other(win.moving)
                    readonly property bool targeted: candidate && win.destination === index
                    readonly property color tint: win.tone(index)
                    objectName: "seat"+index
                    visible: !win.narrow || win.compactSeat === index
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.minimumWidth: 0
                    Layout.fillHeight: true
                    radius: 9
                    border.color: candidate ? tint : win.line
                    border.width: candidate ? 2 : 1
                    color: win.card
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 2
                        spacing: 0
                        Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: 57
                            color: "transparent"
                            Rectangle {
                                anchors.bottom: parent.bottom
                                width: parent.width
                                height: 1
                                color: win.line
                            }
                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 14
                                anchors.rightMargin: 14
                                spacing: 9
                                Rectangle { implicitWidth: 3; implicitHeight: 28; radius: 2; color: seat.tint }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 3
                                    RowLayout {
                                        spacing: 9
                                        TextLine { text: win.names[seat.index]; font.pixelSize: 17; font.bold: true }
                                        Caption { text: "seat"+seat.index; color: seat.tint }
                                    }
                                    Caption {
                                        Layout.fillWidth: true
                                        text: win.snapshot.sessions?.[seat.index] ?? "读取中…"
                                    }
                                }
                                Tag {
                                    title: seat.candidate ? (seat.targeted ? "松开切换" : "拖到此处") : seat.units.length+" 台设备"
                                    tint: seat.tint
                                }
                            }
                        }
                        ListView {
                            id: list
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            Layout.margins: 4
                            clip: true
                            model: seat.units
                            spacing: 2
                            boundsBehavior: Flickable.StopAtBounds
                            C.ScrollBar.vertical: C.ScrollBar { }
                            K.PlaceholderMessage {
                                anchors.centerIn: parent
                                width: parent.width*0.8
                                visible: list.count === 0
                                icon.name: "input-gaming"
                                text: win.search ? "无匹配设备" : "暂无此类设备"
                                explanation: "可将另一席位的 USB 设备拖到这里"
                            }
                            delegate: C.AbstractButton {
                                id: row
                                required property var modelData
                                readonly property bool displayOnly: win.detailsOnly(modelData)
                                readonly property bool movable: modelData.kind !== "headset" && !win.backend?.busy
                                objectName: "device-"+modelData.key
                                width: list.width - (list.contentHeight > list.height ? 22 : 0)
                                height: Math.max(49,labels.implicitHeight+9)
                                hoverEnabled: true
                                Accessible.name: modelData.name+"  "+modelData.status
                                onClicked: win.inspect(modelData.key,modelData.name)
                                background: Rectangle {
                                    radius: 12
                                    border.color: row.visualFocus ? seat.tint : "transparent"
                                    color: row.hovered || grip.containsMouse || quick.hovered ? Qt.alpha(seat.tint,0.09) : "transparent"
                                    Behavior on color { ColorAnimation { duration: 100 } }
                                }
                                contentItem: RowLayout {
                                    spacing: win.narrow ? 8 : 12
                                    Glyph {
                                        Layout.leftMargin: 10
                                        implicitWidth: 21
                                        kind: row.modelData.icon || row.modelData.kind
                                        ink: win.muted
                                    }
                                    ColumnLayout {
                                        id: labels
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        Layout.preferredWidth: 1
                                        spacing: 1
                                        TextLine {
                                            Layout.fillWidth: true
                                            text: win.shortName(row.modelData)
                                            font.weight: Font.Medium
                                        }
                                        Caption {
                                            Layout.fillWidth: true
                                            text: row.modelData.detail
                                        }
                                    }
                                    RowLayout {
                                        id: power
                                        readonly property string battery: win.charge[row.modelData.key] || ""
                                        readonly property bool stale: battery.startsWith("上次 ")
                                        readonly property int level: parseInt(battery.replace("上次 ", "")) || 0
                                        readonly property color tint: stale ? win.muted : level <= 20 ? win.warning : win.positive
                                        spacing: 6
                                        Rectangle {
                                            visible: power.battery.includes("%")
                                            implicitWidth: 22
                                            implicitHeight: 12
                                            radius: 3
                                            color: "transparent"
                                            border.color: power.tint
                                            Rectangle {
                                                x: 2; y: 2; radius: 1
                                                height: 8; width: Math.round(18 * power.level / 100)
                                                color: power.tint
                                            }
                                            Rectangle { x: 22; y: 4; width: 2; height: 4; color: power.tint }
                                        }
                                        Caption {
                                            text: power.battery && row.modelData.kind === "headset" && !row.modelData.active ? "未连接 · " + power.battery : power.battery || row.modelData.status
                                            color: power.battery ? power.tint : row.modelData.active || row.modelData.kind === "headset" ? win.muted : win.warning
                                            font.bold: !!power.battery && !power.stale
                                            Accessible.name: power.battery ? "电量 " + power.battery : text
                                        }
                                    }
                                    Glyph {
                                        Layout.rightMargin: 10
                                        kind: row.modelData.kind === "headset" ? "radio" : row.displayOnly ? row.modelData.icon : "drag"
                                        ink: win.muted
                                        implicitWidth: 17
                                        opacity: quick.visible ? 0 : 1
                                    }
                                }
                                MouseArea {
                                    id: grip
                                    anchors.fill: parent
                                    enabled: row.movable
                                    cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                                    preventStealing: true
                                    hoverEnabled: true
                                    C.ToolTip.visible: containsMouse && !pressed && !win.dragging
                                    C.ToolTip.delay: 800
                                    C.ToolTip.text: row.displayOnly ? "接口跟随显卡，点击查看详情" : "拖到另一席位 · 点击查看详情"
                                    property point origin
                                    property bool moved: false
                                    onPressed: mouse => { moved=false; origin=Qt.point(mouse.x,mouse.y) }
                                    onPositionChanged: mouse => {
                                        if (!pressed || (moved && !win.dragging)) return
                                        if (!moved && Math.hypot(mouse.x-origin.x,mouse.y-origin.y)<win.backend.dragDistance) return
                                        moved=true
                                        let pt=mapToItem(ghost.parent,mouse.x,mouse.y)
                                        ghost.x=pt.x-ghost.width/2
                                        ghost.y=pt.y-ghost.height/2
                                        win.moving=row.modelData
                                    }
                                    onReleased: mouse => {
                                        if (win.dragging) {
                                            ghost.Drag.drop()
                                            win.moving=null
                                            win.destination=-1
                                        } else if (!moved && containsMouse) row.clicked()
                                    }
                                    onCanceled: win.cancelDrag()
                                    Component.onDestruction: if (pressed) win.cancelDrag()
                                }
                                ActionButton {
                                    id: quick
                                    anchors.right: parent.right
                                    anchors.verticalCenter: parent.verticalCenter
                                    visible: row.movable && !row.modelData.physical && !row.displayOnly && !win.dragging &&
                                        (win.narrow || row.hovered || grip.containsMouse || hovered || visualFocus)
                                    symbol: "arrow"
                                    rotation: seat.index ? 180 : 0
                                    tint: seat.tint
                                    Accessible.name: "切换给 "+win.names[1-seat.index]
                                    onClicked: win.ask(row.modelData,1-seat.index)
                                }
                            }
                        }
                    }
                    Rectangle {
                        anchors.fill: parent
                        radius: parent.radius
                        visible: seat.targeted
                        color: Qt.alpha(seat.tint,0.10)
                        border.color: seat.tint
                        border.width: 2
                    }
                    DropArea {
                        anchors.fill: parent
                        enabled: seat.candidate
                        keys: ["seat-device"]
                        onEntered: win.destination=seat.index
                        onExited: win.destination=-1
                        onDropped: drop => {
                            drop.acceptProposedAction()
                            win.ask(win.moving,seat.index)
                        }
                    }
                }
            }
        }
        Rectangle {
            objectName: "banner"
            Layout.fillWidth: true
            implicitHeight: 36
            radius: 6
            color: win.dragging && win.narrow ? Qt.alpha(win.accent,0.24) : "transparent"
            border.color: "transparent"
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 14
                anchors.rightMargin: 8
                spacing: 9
                Glyph { visible: !win.narrow || win.dragging; kind: win.dragging ? "swap" : "drag"; ink: win.muted; implicitWidth: 18 }
                Caption {
                    Layout.fillWidth: true
                    text: win.backend?.busy ? "正在处理席位切换…" : win.dragging ?
                        (win.narrow ? "在此松开，切换给 "+win.names[win.other(win.moving)] : "拖到另一席位后松开   ·   Esc 取消") :
                        win.narrow ? "" : "拖动 USB 设备切换席位，单击查看详情"
                }
                ActionButton {
                    objectName: "transfer"
                    text: "八位堂 → " + win.names[1-win.owner]
                    symbol: "pad"
                    tint: win.tone(1-win.owner)
                    enabled: !win.backend?.busy && !win.dragging && !!win.snapshot.rows
                    visible: !win.dragging
                    onClicked: win.ask(win.selected,1-win.owner)
                }
            }
            DropArea {
                anchors.fill: parent
                enabled: win.narrow && win.dragging
                keys: ["seat-device"]
                onDropped: drop => {
                    drop.acceptProposedAction()
                    win.ask(win.moving,win.other(win.moving))
                }
            }
        }
    }
    Shortcut { sequence: "Escape"; enabled: win.dragging; onActivated: win.cancelDrag() }
    Rectangle {
        id: ghost
        visible: win.dragging
        z: 50
        width: Math.min(290, ghostLabel.implicitWidth+74)
        height: 48
        radius: 14
        color: win.ink
        Drag.active: win.dragging
        Drag.keys: ["seat-device"]
        Drag.hotSpot.x: width/2
        Drag.hotSpot.y: height/2
        RowLayout {
            anchors.fill: parent
            anchors.margins: 12
            Glyph { kind: win.moving?.icon ?? "usb"; ink: win.paper }
            TextLine {
                id: ghostLabel
                Layout.fillWidth: true
                text: win.moving?.name ?? ""
                color: win.paper
                font.bold: true
            }
        }
    }
    C.Dialog {
        id: confirm
        objectName: "confirm"
        property int targetSeat: 0
        property var device: ({})
        anchors.centerIn: parent
        width: Math.min(win.width-36,480)
        modal: true
        title: "切换给 "+win.names[targetSeat]+"？"
        contentItem: ColumnLayout {
            spacing: 12
            TextLine { Layout.fillWidth: true; text: win.labelFor(confirm.device) || ""; font.bold: true }
            TextLine {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: confirm.device.physical ? (confirm.targetSeat === 0 ?
                      "将 IOC 切到独显 HDMI，扩展至主屏右侧。Ruby 无需登录，若正在使用会失去画面。请先保存工作，物理换源曾导致整机冻结。" :
                      "将 IOC 切回核显 DP，确认输入后关闭 HDMI 扩展。请先保存工作。") :
                      confirm.device.um ? "所有八位堂 USB 手柄将一起切换。当前游戏中的八位堂输入会中断。重启后保留分配。" :
                      "该 USB 设备的所有接口会一起转移。请先暂停使用，确认目标席位已登录。切换需要系统授权，未确认保留会自动撤回。"
            }
            TextLine {
                Layout.fillWidth: true
                visible: confirm.device.kind==="hub"
                wrapMode: Text.Wrap
                color: win.warning
                text: "同时切换当前下游设备（含其关联接收器）：" + (confirm.device.group?.join("、") || "无")
            }
            TextLine {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                visible: confirm.device.kind==="usb" || confirm.device.kind==="hub"
                text: "系统服务仍可使用设备。席位分配不会迁移蓝牙配对、网络连接、挂载或音频会话。"
            }
        }
        footer: C.DialogButtonBox {
            C.Button { text: "取消"; C.DialogButtonBox.buttonRole: C.DialogButtonBox.RejectRole }
            C.Button { text: "确认切换"; C.DialogButtonBox.buttonRole: C.DialogButtonBox.AcceptRole }
        }
        onAccepted: win.backend.transfer(device.key,device.members || "",targetSeat)
    }
    C.Dialog {
        id: keep
        objectName: "keep"
        property int seconds: 24
        property string device
        modal: true
        anchors.centerIn: parent
        width: Math.min(win.width-36,460)
        title: "保留这次切换？"
        contentItem: ColumnLayout {
            TextLine { Layout.fillWidth: true; text: keep.device; font.bold: true }
            TextLine { Layout.fillWidth: true; text: keep.seconds+" 秒后自动撤回。确认键鼠可用后点击「保留」，重启后仍生效。"; wrapMode: Text.Wrap }
            C.ProgressBar { Layout.fillWidth: true; from:0; to:24; value: keep.seconds }
        }
        Timer {
            interval: 1000
            repeat: true
            running: keep.visible
            onTriggered: if (--keep.seconds<=0) keep.reject()
        }
        footer: C.DialogButtonBox {
            C.Button { text: "撤回"; C.DialogButtonBox.buttonRole: C.DialogButtonBox.RejectRole }
            C.Button { text: "保留"; C.DialogButtonBox.buttonRole: C.DialogButtonBox.AcceptRole }
        }
        onAccepted: win.backend.decide(true)
        onRejected: win.backend.decide(false)
    }
    C.Dialog {
        id: info
        objectName: "details"
        property string deviceKey: ""
        property var device: win.shown.find(r=>r.key===deviceKey)
        anchors.centerIn: parent
        width: Math.min(win.width-36,580)
        height: Math.min(win.height-50,470)
        modal: true
        title: "设备详情"
        onVisibleChanged: win.backend?.visibility(win.observing, visible)
        onClosed: win.backend?.cancelMeter()
        header: ColumnLayout {
            C.Label {
                Layout.fillWidth: true
                Layout.margins: 12
                text: info.title
                font.bold: true
                elide: Text.ElideRight
            }
            RowLayout {
                visible: !!info.device?.event
                Layout.leftMargin: 12
                Layout.rightMargin: 12
                C.Button { text: "测速"; onClicked: win.backend.measure(info.deviceKey) }
                C.Label { id: measurement; Layout.fillWidth: true; wrapMode: Text.Wrap }
            }
        }
        contentItem: C.ScrollView {
            C.TextArea {
                id: body
                readOnly: true
                selectByMouse: true
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
            }
        }
        footer: C.DialogButtonBox {
            C.Button {
                visible: ["20bc:5127","373b:1216","320f:5088","3554:fa09","1532:00ab","2dc8:310b"].includes(info.device?.code)
                enabled: !win.backend?.reading && !win.backend?.busy
                text: "授权查电量"
                C.DialogButtonBox.buttonRole: C.DialogButtonBox.ActionRole
                onClicked: win.backend.readRestricted()
            }
            C.Button {
                visible: !!info.device && !win.detailsOnly(info.device)
                enabled: !win.backend?.busy
                text: info.device ? "切换给 "+win.names[win.other(info.device)] : ""
                C.DialogButtonBox.buttonRole: C.DialogButtonBox.ActionRole
                onClicked: {
                    info.close()
                    win.ask(info.device,win.other(info.device))
                }
            }
            C.Button { text: "关闭"; C.DialogButtonBox.buttonRole: C.DialogButtonBox.RejectRole }
        }
        function refreshDetails() {
            const value = win.backend.details(deviceKey)
            if (body.text !== value) body.text = value
        }
        onOpened: {
            measurement.text = "持续移动 5 秒，测量输入帧率"
            refreshDetails()
        }
        Connections {
            target: win.backend
            enabled: info.visible
            function onTick() { info.refreshDetails() }
            function onMeasured(value: string) { measurement.text = value }
        }
    }
}
