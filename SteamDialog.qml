pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as C
import org.kde.kirigami as K

C.Dialog {
    id: view
    required property var backend
    readonly property var dataSet: backend?.steamState ?? ({})
    readonly property bool loading: !!backend?.steamBusy
    anchors.centerIn: parent
    width: Math.min(parent.width - 24, 710)
    height: Math.min(parent.height - 32, 580)
    title: "Steam 游戏共享"
    objectName: "steamDialog"
    modal: true
    onOpened: backend.steamAction("scan", "")
    footer: C.DialogButtonBox {
        C.Button { text: "关闭"; C.DialogButtonBox.buttonRole: C.DialogButtonBox.RejectRole }
    }
    contentItem: ColumnLayout {
        spacing: 10
        C.Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: view.dataSet.registered === undefined ? (view.loading ? "正在检查共享库…" : "共享库不可用") :
                "已登记 " + view.dataSet.registered + " 款   ·   待处理 " + view.dataSet.issues +
                "   ·   Ruby Steam " + (view.dataSet.running ? "运行中" : "未运行") +
                (view.dataSet.network ? "   ·   隔离网络 " + (view.dataSet.network === "active" ? "运行中" : "未启动") : "")
        }
        Flow {
            Layout.fillWidth: true
            spacing: 6
            enabled: !view.loading
            C.Button { text: "重新检查"; onClicked: view.backend.steamAction("scan","") }
            C.Button {
                visible: view.dataSet.owner === true
                enabled: !view.dataSet.running
                text: "扫描并共享新游戏…"
                onClicked: confirm.open()
            }
            C.Button {
                visible: view.dataSet.owner === false
                enabled: !view.dataSet.running
                text: "同步游戏"
                onClicked: view.backend.steamAction("sync","")
            }
            C.Button {
                visible: view.dataSet.owner === false
                enabled: !view.dataSet.running
                text: "启动 Steam"
                onClicked: view.backend.steamAction("launch","")
            }
        }
        C.Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            text: view.loading ? "处理中…" : view.dataSet.error || view.dataSet.note ||
                  (view.dataSet.running ? "Ruby 正在使用 Steam，退出后再同步或新增游戏。" :
                  view.dataSet.owner ? "Robin 维护游戏文件。请在 Ruby 席位同步并启动客户端。" :
                  "遇到清单读取问题，请在 Robin 席位修复对应游戏。")
            color: view.dataSet.error ? K.Theme.negativeTextColor : K.Theme.textColor
        }
        K.SearchField { id: search; Layout.fillWidth: true; placeholderText: "搜索游戏名称或 AppID" }
        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: (view.dataSet.rows || []).filter(r => (r.title + " " + r.appid).toLowerCase().includes(search.text.trim().toLowerCase()))
            C.ScrollBar.vertical: C.ScrollBar {}
            delegate: RowLayout {
                id: game
                required property var modelData
                width: ListView.view.width - 16
                height: 52
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    spacing: 2
                    C.Label {
                        Layout.fillWidth: true
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        text: game.modelData.title
                    }
                    C.Label { text: "AppID " + game.modelData.appid; font: K.Theme.smallFont; opacity: 0.7 }
                }
                C.Label {
                    text: game.modelData.status
                    color: game.modelData.status === "共享源就绪" ? K.Theme.positiveTextColor : K.Theme.neutralTextColor
                    C.ToolTip.visible: reasonHover.hovered && !!game.modelData.reason
                    C.ToolTip.text: game.modelData.reason || ""
                    HoverHandler { id: reasonHover }
                }
                C.Button {
                    visible: game.modelData.fix
                    enabled: !view.loading
                    text: "修复只读权限"
                    onClicked: view.backend.steamAction("repair", game.modelData.appid)
                }
            }
        }
    }
    C.Dialog {
        id: confirm
        anchors.centerIn: parent
        width: Math.min(view.width - 32, 435)
        height: 230
        title: "共享所有符合条件的新游戏？"
        modal: true
        footer: C.DialogButtonBox {
            C.Button { text: "取消"; C.DialogButtonBox.buttonRole: C.DialogButtonBox.RejectRole }
            C.Button { text: "确认共享"; C.DialogButtonBox.buttonRole: C.DialogButtonBox.AcceptRole }
        }
        contentItem: C.Label {
            wrapMode: Text.Wrap
            text: "立即运行现有自动共享服务，登记 Robin 已安装完成且通过存档隔离检查的新游戏。已登记后被 Ruby 卸载的游戏不会重新安装。可能需要系统授权。"
        }
        onAccepted: view.backend.steamAction("share","")
    }
}
