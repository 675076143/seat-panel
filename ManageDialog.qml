pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as C
import org.kde.kirigami as K

C.Dialog {
    id: view
    required property var backend
    required property bool observing
    readonly property bool sampling: observing && visible && section === 4
    onSamplingChanged: backend?.monitoring(sampling)
    signal steamRequested()
    objectName: "manageDialog"
    property int section: 0
    readonly property string page: ["audio", "display", "sessions", "health", "performance"][section]
    readonly property var state: backend?.desk.page === page ? backend.desk : ({})
    readonly property bool busy: backend?.deskBusy ?? false
    readonly property var outputs: state.outputs || []
    readonly property var problems: (state.rows || []).filter(r => !r.ok)
    property bool changing: false
    function request(action="scan", key="", value="") { if (section !== 4) backend.manage(page, action, key, value) }
    function showPage(index) {
        if (busy) { open(); return }
        section = index
        scroll.C.ScrollBar.vertical.position = 0
        open()
        request()
    }
    function screenName(key) {
        const row = (backend.state.rows || []).find(r => r.key.endsWith("-"+key) && ["screen","hdmi_audio"].includes(r.kind))
        return row ? row.name + "  ·  " + key : key
    }
    width: Math.min(parent.width - 22, 710)
    height: Math.min(parent.height - 26, 610)
    anchors.centerIn: parent
    modal: true
    title: "席位管理"
    closePolicy: changing ? C.Popup.NoAutoClose : C.Popup.CloseOnEscape
    footer: C.DialogButtonBox {
        C.Button {
            visible: view.section < 3
            enabled: !view.busy
            text: ["音频设置","显示设置","锁屏设置",""][view.section]
            C.DialogButtonBox.buttonRole: C.DialogButtonBox.ActionRole
            onClicked: view.backend.settings(["kcm_pulseaudio","kcm_kscreen","kcm_screenlocker"][view.section])
        }
        C.Button {
            visible: view.section === 3
            text: "Steam 检查"
            C.DialogButtonBox.buttonRole: C.DialogButtonBox.ActionRole
            onClicked: view.steamRequested()
        }
        C.Button { text: "关闭"; enabled: !view.changing; C.DialogButtonBox.buttonRole: C.DialogButtonBox.RejectRole }
    }
    component Label: C.Label {
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
    }
    component Hint: Label { opacity: 0.75; font: K.Theme.smallFont }
    component Group: ColumnLayout {
        Layout.fillWidth: true
        spacing: 6
        K.Separator { Layout.fillWidth: true; Layout.bottomMargin: 5 }
    }
    contentItem: ColumnLayout {
        spacing: 9
        RowLayout {
            Layout.fillWidth: true
            C.TabBar {
                id: tabs
                Layout.fillWidth: true
                enabled: !view.busy
                currentIndex: view.section
                Repeater {
                    model: ["音频", "显示", "会话", "诊断", "性能"]
                    C.TabButton {
                        required property int index
                        required property string modelData
                        text: modelData
                        onClicked: view.showPage(index)
                    }
                }
            }
            C.ToolButton {
                visible: view.section !== 4
                icon.name: "view-refresh"
                Accessible.name: "重新检查"
                enabled: !view.busy
                onClicked: view.request()
            }
        }
        Hint {
            text: ["当前桌面的音频输出与应用路由", "仅调整当前桌面已启用的屏幕，15 秒内未确认会自动恢复",
                   "双席位用户资源 · CPU 每个逻辑核心计 100% · 仅可锁定本人桌面",
                   "当前用户服务与系统共享任务 · " + view.problems.length + " 项需关注",
                   "每 2 秒采样 · CPU 按整机计算 · 显卡为全卡负载，与输出席位无关"][view.section]
        }
        C.ProgressBar { Layout.fillWidth: true; visible: view.busy; indeterminate: visible }
        Label {
            visible: text.length > 0
            text: view.state.error || view.state.note || ""
            color: view.state.error ? K.Theme.negativeTextColor : K.Theme.positiveTextColor
        }
        C.ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth
            ColumnLayout {
                width: scroll.availableWidth - 10
                spacing: 14
                enabled: !view.busy
                Label {
                    visible: !view.busy && !view.state.error && view.section < 2 && !view.outputs.length
                    text: "没有可用输出，请打开诊断检查服务。"
                }
                Repeater {
                    model: view.sampling ? (view.backend?.metrics || []) : []
                    ColumnLayout {
                        id: stat
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: 4
                        RowLayout {
                            Label { text: stat.modelData.title; font.bold: true }
                            C.Label { text: stat.modelData.value < 0 ? "—" : stat.modelData.value.toFixed(1) + "%" }
                        }
                        Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: 4
                            radius: 2
                            color: Qt.alpha(K.Theme.textColor, 0.1)
                            Rectangle {
                                height: parent.height
                                radius: 2
                                width: parent.width * Math.min(1,Math.max(0,stat.modelData.value/100))
                                color: stat.modelData.value > 90 ? K.Theme.neutralTextColor : K.Theme.highlightColor
                            }
                        }
                        Hint { text: stat.modelData.detail }
                    }
                }
                Repeater {
                    model: view.page === "audio" ? view.outputs : []
                    Group {
                        id: speaker
                        required property var modelData
                        RowLayout {
                            Label { text: speaker.modelData.title; font.bold: speaker.modelData.default }
                            C.Button {
                                text: speaker.modelData.default ? "默认输出" : "设为默认"
                                enabled: !speaker.modelData.default
                                onClicked: view.request("default",speaker.modelData.key)
                            }
                        }
                        RowLayout {
                            C.ToolButton {
                                icon.name: speaker.modelData.muted ? "audio-volume-muted" : "audio-volume-high"
                                Accessible.name: speaker.modelData.muted ? "取消静音" : "静音"
                                onClicked: view.request("mute",speaker.modelData.key,speaker.modelData.muted ? "0":"1")
                            }
                            C.Slider {
                                id: level
                                Layout.fillWidth: true
                                from: 0; to: 100; stepSize: 0
                                value: speaker.modelData.volume
                                Accessible.name: speaker.modelData.title
                                onMoved: if (!pressed) applyVolume.restart()
                                onPressedChanged: if (!pressed) applyVolume.restart()
                                Timer {
                                    id: applyVolume
                                    interval: 180
                                    onTriggered: if (!level.pressed && Math.round(level.value) !== speaker.modelData.volume)
                                        view.request("volume",speaker.modelData.key,String(Math.round(level.value)))
                                }
                            }
                            C.Label { text: (level.pressed ? Math.round(level.value) : speaker.modelData.volume)+"%" }
                        }
                    }
                }
                Repeater {
                    model: view.page === "audio" ? (view.state.streams || []) : []
                    Group {
                        id: stream
                        required property var modelData
                        Label { text: "应用输出 · " + stream.modelData.title }
                        C.ComboBox {
                            Layout.fillWidth: true
                            model: view.outputs
                            textRole: "title"
                            currentIndex: view.outputs.findIndex(s=>s.index===stream.modelData.sink)
                            onActivated: index => view.request("route",stream.modelData.key,view.outputs[index].key)
                        }
                    }
                }
                Group {
                    id: loan
                    readonly property var info: view.state.loan || ({})
                    visible: view.page === "display" && !!info.side
                    RowLayout {
                        Layout.fillWidth: true
                        Label { text: "借屏  ·  IOC 27M2V-D"; font.bold: true; Layout.fillWidth: true }
                        C.Button {
                            text: loan.info.running ? "归还" : loan.info.side === "offer" ? "允许借屏" : "借用"
                            onClicked: view.request(loan.info.running ? "return" : loan.info.side)
                        }
                    }
                    Hint {
                        text: loan.info.running ? "借屏服务运行中，等待连接或正在扩展。任一席位均可归还。"
                            : loan.info.side === "offer" ? "允许后 90 秒内 Robin 可在此全屏显示扩展桌面。Alt+Tab 可切回控制台。"
                            : "先在 Ruby 允许借屏，再选择虚拟屏幕。仅传输扩展画面，不切换 HDMI。"
                    }
                    Timer {
                        interval: 3000
                        running: loan.visible && view.visible && !!loan.info.running
                        repeat: true
                        onTriggered: if (!view.busy && !view.changing) view.request()
                    }
                }
                Repeater {
                    model: view.page === "display" ? view.outputs : []
                    Group {
                        id: screen
                        required property var modelData
                        Label { text: view.screenName(screen.modelData.key); font.bold: true }
                        Hint { text: screen.modelData.enabled ? "已启用  ·  缩放 " + screen.modelData.scale + "%  ·  HDR " + (screen.modelData.hdr ? "开" : "关") : "已连接 · 未启用" }
                        RowLayout {
                            visible: screen.modelData.enabled
                            C.ComboBox {
                                id: mode
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                model: screen.modelData.modes
                                textRole: "title"
                                currentIndex: screen.modelData.modes.findIndex(m=>m.key===screen.modelData.current)
                            }
                            C.Button {
                                text: "试用"
                                enabled: mode.currentIndex >= 0 && screen.modelData.modes[mode.currentIndex]?.key !== screen.modelData.current
                                onClicked: {
                                    view.changing = true
                                    view.request("mode",screen.modelData.key,screen.modelData.modes[mode.currentIndex].key)
                                }
                            }
                        }
                    }
                }
                Repeater {
                    model: view.page === "sessions" ? (view.state.rows || []) : []
                    Group {
                        id: session
                        required property var modelData
                        RowLayout {
                            Label { font.bold: true; text: session.modelData.title+" · "+session.modelData.seat+(session.modelData.local ? "  当前用户":"") }
                            C.Button {
                                visible: !!session.modelData.local && !session.modelData.locked
                                text: "锁定桌面"
                                onClicked: view.request("lock",session.modelData.key)
                            }
                        }
                        Label { text: session.modelData.subtitle }
                        Hint { visible: !!session.modelData.active; text: session.modelData.usage+"\n登录时间  "+(session.modelData.since || "") }
                    }
                }
                Repeater {
                    model: view.page === "health" ? (view.state.rows || []) : []
                    Group {
                        id: check
                        required property var modelData
                        RowLayout {
                            Label { text: check.modelData.title }
                            C.Label { text: check.modelData.status; color: check.modelData.ok ? K.Theme.positiveTextColor : K.Theme.negativeTextColor }
                            C.Button {
                                visible: !!check.modelData.inspect
                                text: "日志"
                                onClicked: view.request("logs",check.modelData.key)
                            }
                            C.Button {
                                visible: !!check.modelData.fix
                                text: "启动"
                                onClicked: view.request("start",check.modelData.key)
                            }
                        }
                        Hint { visible: !!check.modelData.reason; text: check.modelData.reason || "" }
                    }
                }
            }
        }
    }
    Connections {
        target: view.backend
        function onPreviewMode() { prompt.left = 15; prompt.open() }
        function onDeskChanged() {
            if (!view.backend.deskBusy) {
                view.changing = false
                prompt.close()
            }
        }
    }
    C.Dialog {
        id: prompt
        objectName: "modePrompt"
        property int left: 15
        anchors.centerIn: parent
        width: Math.min(350, view.width - 20)
        height: 170
        modal: true
        title: "保留显示模式？"
        contentItem: Label { text: prompt.left + " 秒后恢复原模式" }
        Timer { interval: 1000; repeat: true; running: prompt.visible; onTriggered: if (--prompt.left <= 0) prompt.reject() }
        onAccepted: view.backend.chooseMode(true)
        onRejected: view.backend.chooseMode(false)
        footer: C.DialogButtonBox {
            C.Button { text: "恢复"; C.DialogButtonBox.buttonRole: C.DialogButtonBox.RejectRole }
            C.Button { text: "保留"; C.DialogButtonBox.buttonRole: C.DialogButtonBox.AcceptRole }
        }
    }
}
