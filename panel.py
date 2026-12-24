import subprocess
import sys
import time
from pathlib import Path
from collections import deque
from PyQt6.QtCore import Qt, QTimer, QThread, pyqtSignal, QProcess, QSize
from PyQt6.QtGui import QIcon, QFont, QPixmap, QPainter
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import (QApplication, QWidget, QLabel, QPushButton, QFrame,
    QHBoxLayout, QVBoxLayout, QScrollArea, QMessageBox, QButtonGroup, QDialog,
    QPlainTextEdit, QSizePolicy)
from devices import scan, NAMES

ROOT = Path(__file__).resolve().parent
ACCENTS = [('#4356c9','#e9edff'),('#007a68','#daf6ec')]
ICONS = {
    'pad': 'M8 6h8c3 0 4 2 5 7l.7 4q.1 3-3 2l-4-4H9l-4 4q-3 1-3-2l1-5q1-6 5-6ZM6 10.5h4M8 8.5v4M15 11.5h.3M17.5 9.5h.3',
    'screen': 'M4 4h16q2 0 2 2v10q0 1-2 1H4q-2 0-2-1V6q0-2 2-2ZM12 17v4M7 21h10',
    'input': 'M3 5h18q1 0 1 1v12q0 1-1 1H3q-1 0-1-1V6q0-1 1-1ZM6 9h.2M10 9h.2M14 9h.2M18 9h.2M6 12h.2M10 12h.2M14 12h.2M18 12h.2M8 15.5h8',
    'mouse': 'M5 10a7 7 0 0 1 14 0v5a7 7 0 0 1-14 0ZM12 7v4',
    'usb': 'M12 19V3M9 6l3-3 3 3M5 9v4l7 4M19 8v3l-7 4M4 9a1 1 0 1 0 2 0a1 1 0 1 0-2 0M18 7h2v2h-2ZM10 20a2 2 0 1 0 4 0a2 2 0 1 0-4 0',
    'hub': 'M3 14h18v6H3ZM12 14V4M8 4h8M7 17h1M12 17h1M17 17h1',
}
STYLE = """
QWidget {color:#212a45; background:transparent; font-size:14px;}
QToolTip {color:white;background:#202844;padding:5px;}
QWidget#main,QDialog,QMessageBox {background:#f3f5fa;}
QFrame#card,QFrame#top {background:white;border:1px solid #dfe4ef;border-radius:16px;}
QPushButton {background:white;padding:8px 14px;border:1px solid #dce1ed;border-radius:9px;font-weight:600;}
QPushButton:hover {background:#edf1ff;color:#344bc0;}
QPushButton:focus {border:1px solid #8997f4;}
QPushButton:disabled {color:#a1acc3;background:#e4e8f0;}
QPushButton#primary {background:#4356c9;color:white;border:0;padding:11px 20px;}
QPushButton#primary:hover {background:#3548b9;}
QPushButton#primary:disabled {background:#a6afcf;}
QPushButton#filter {border:none;background:transparent;color:#626f89;padding:7px 13px;}
QPushButton#filter:checked {color:#3348bd;background:#e1e7fc;}
QPushButton#item {text-align:left;background:white;border:0;border-top:1px solid #edf0f6;border-radius:0;}
QPushButton#item:hover,QPushButton#item:focus {background:#f4f7ff;}
QScrollArea {border:0;}
QScrollBar:vertical {background:transparent;width:7px;}
QScrollBar::handle:vertical {background:#ced5e5;border-radius:3px;min-height:24px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QPlainTextEdit {border:1px solid #dde3ee;border-radius:10px;background:white;padding:12px;}
"""


def label(text, size=14, color='#202a46', bold=False):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setStyleSheet(f'font-size:{size}px;color:{color};font-weight:{650 if bold else 400};')
    return w


def box(layout, parent=None, margin=0, spacing=0):
    b = layout(parent)
    b.setContentsMargins(margin,margin,margin,margin)
    b.setSpacing(spacing)
    return b


def icon(kind, tint, size=23):
    pix = QPixmap(size*2,size*2)
    pix.fill(Qt.GlobalColor.transparent)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<path d="{ICONS[kind]}" fill="none" stroke="{tint}" stroke-width="1.7" '
           'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    painter = QPainter(pix)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    pix.setDevicePixelRatio(2)
    w = QLabel()
    w.setPixmap(pix)
    return w


class Reader(QThread):
    result = pyqtSignal(object)
    def run(self):
        try:
            self.result.emit(scan())
        except (OSError, RuntimeError, TimeoutError, subprocess.SubprocessError) as e:
            self.result.emit(str(e))


class Panel(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName('main')
        self.setWindowTitle('席位控制台')
        self.resize(1060,820)
        self.setMinimumSize(820,530)
        self.history = deque(maxlen=150)
        self.old = {}
        self.last = None
        self.snapshot = None
        self.busy = False
        self.filter = 0
        main = box(QVBoxLayout,self,22,14)
        title = box(QHBoxLayout,spacing=12)
        logo = QLabel()
        logo.setPixmap(QApplication.windowIcon().pixmap(38,38))
        title.addWidget(logo)
        title.addWidget(label('席位控制台',24,bold=True))
        title.addStretch()
        self.stamp = label('正在读取…',12,'#63708a')
        title.addWidget(self.stamp)
        activity = QPushButton('连接记录')
        activity.clicked.connect(self.events)
        title.addWidget(activity)
        main.addLayout(title)
        top = QFrame(objectName='top')
        bar = box(QHBoxLayout,top,18,16)
        bar.addWidget(icon('pad','#4356c9',32))
        texts = box(QVBoxLayout,spacing=4)
        self.pad = label('八位堂 USB',17,bold=True)
        self.note = label('正在检查接收器',13,'#5c6883')
        texts.addWidget(self.pad)
        texts.addWidget(self.note)
        bar.addLayout(texts,1)
        self.switch = QPushButton('切换席位',objectName='primary')
        self.switch.setEnabled(False)
        self.switch.clicked.connect(self.transfer)
        bar.addWidget(self.switch)
        main.addWidget(top)
        controls = box(QHBoxLayout,spacing=4)
        group = QButtonGroup(self)
        for i,t in enumerate(('常用设备','手柄','显示器','全部设备')):
            b = QPushButton(t,objectName='filter')
            b.setCheckable(True)
            b.setChecked(i==0)
            group.addButton(b,i)
            controls.addWidget(b)
        group.idClicked.connect(self.select)
        controls.addStretch()
        controls.addWidget(label('点击设备查看接口和归属',12,'#75819a'))
        main.addLayout(controls)
        columns = box(QHBoxLayout,spacing=16)
        self.cards = []
        for i,name in enumerate(NAMES):
            c,bg = ACCENTS[i]
            card = QFrame(objectName='card')
            col = box(QVBoxLayout,card,10)
            hdr = box(QHBoxLayout,margin=10,spacing=12)
            avatar = label('R' if i==0 else 'Ru',18,c,True)
            avatar.setFixedSize(44,44)
            avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
            avatar.setStyleSheet(avatar.styleSheet()+f'background:{bg};border-radius:14px;')
            hdr.addWidget(avatar)
            meta = box(QVBoxLayout,spacing=3)
            meta.addWidget(label(name+'   /   seat'+str(i),17,bold=True))
            session = label('',13,'#63708a')
            meta.addWidget(session)
            hdr.addLayout(meta,1)
            count = label('',13,c,True)
            hdr.addWidget(count)
            col.addLayout(hdr)
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            col.addWidget(area,1)
            self.cards.append((area,session,count))
            columns.addWidget(card,1)
        main.addLayout(columns,1)
        self.footer = label('仅读取设备状态，不采集键盘、鼠标或手柄输入。',12,'#66738c')
        main.addWidget(self.footer)
        self.worker = Reader(self)
        self.worker.result.connect(self.update_data)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(2500)
        self.refresh()

    def refresh(self):
        if not self.worker.isRunning():
            self.worker.start()

    def select(self,i):
        self.filter = i
        self.last = None
        if self.snapshot:
            self.render()

    def record(self,text):
        self.history.appendleft(time.strftime('%H:%M:%S')+'    '+text)

    def update_data(self,snap):
        if isinstance(snap,str):
            self.stamp.setText('读取失败 · 将重试')
            self.footer.setText(snap[:85])
            return
        now = time.monotonic()
        current = {}
        for r in snap['rows']:
            k = r['key']
            prev = self.old.get(k)
            current[k] = r
            r['time'] = now
            if prev:
                if prev.get('number') != r.get('number') or prev['name']!=r['name']:
                    self.record(k+'  '+prev['name']+' → '+r['name']+'  重新连接')
                elif r['seat']!=prev['seat'] or r['active']!=prev['active']:
                    self.record(r['name']+'  '+r['seat']+'  '+r['status'])
                elif r['kind']=='pad' and r['count'].isdigit() and prev['count'].isdigit():
                    rate = (int(r['count'])-int(prev['count']))/max(.01,now-prev['time'])
                    r['more'] += f'\nUSB 请求约 {max(0,rate):.0f} 次/秒（含轮询，不代表按键次数）'
                    if r['active']:
                        r['status'] = '传输中' if rate>0 else '已识别'
            elif self.old:
                self.record(k+'  '+r['name']+'  接入')
        for k in self.old.keys()-current.keys():
            self.record(k+'  '+self.old[k]['name']+'  断开')
        if not self.snapshot:
            self.record('开始监测本次会话')
        self.old = current
        self.snapshot = snap
        self.stamp.setText('自动刷新   ·   '+time.strftime('%H:%M:%S'))
        self.render()

    def render(self):
        snap = self.snapshot
        owner = snap['owner']
        pads = [r for r in snap['rows'] if r.get('um')]
        mismatch = any(r['seat']!='seat'+str(owner) or r['status']=='席位不一致' for r in pads)
        self.pad.setText('八位堂 USB    →    '+NAMES[owner])
        self.note.setText('设备实际归属与分配不一致，请查看详情' if mismatch else
            (' · '.join(r['status'] for r in pads) if pads else '未接入')+'    /    重启后归 Robin，切换不影响北通')
        if not self.busy:
            self.switch.setEnabled(True)
            self.switch.setText('切换给 '+NAMES[1-owner]+'   →')
        for i,(area,session,count) in enumerate(self.cards):
            session.setText(snap['sessions'][i])
        sig = [(r['key'],r['name'],r['detail'],r['status'],r['seat']) for r in snap['rows']]
        if sig == self.last:
            return
        self.last = sig
        for i,(area,session,count) in enumerate(self.cards):
            rows = [r for r in snap['rows'] if r['seat']=='seat'+str(i) and
                    (self.filter==3 or (self.filter==0 and (r['kind'] in ('input','pad') or
                     (r['kind']=='screen' and r['active']))) or
                     (self.filter==1 and r['kind']=='pad') or (self.filter==2 and r['kind']=='screen'))]
            count.setText(str(len(rows))+' 台设备')
            pos = area.verticalScrollBar().value()
            body = QWidget()
            layout = box(QVBoxLayout,body)
            for r in rows:
                layout.addWidget(self.item(r,i))
            if not rows:
                layout.addWidget(label('该席位暂无此类设备',14,'#73829e'),0,Qt.AlignmentFlag.AlignCenter)
            layout.addStretch()
            area.setWidget(body)
            area.verticalScrollBar().setValue(pos)

    def item(self,r,i):
        button = QPushButton(objectName='item')
        button.setFixedHeight(63)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setAccessibleName(r['name']+' '+r['status'])
        button.clicked.connect(lambda: self.details(r['key']))
        row = box(QHBoxLayout,button,10,12)
        kind = 'mouse' if r['kind']=='input' and any(x in r['name'].lower() for x in ('mouse','basilisk')) else r['kind']
        row.addWidget(icon(kind,ACCENTS[i][0]))
        text = box(QVBoxLayout,spacing=2)
        name = label(r['name'],14,bold=True)
        name.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        name.setToolTip(r['name'])
        text.addWidget(name)
        text.addWidget(label(r['detail'],12,'#697894'))
        row.addLayout(text,1)
        row.addWidget(label(r['status'],12,'#007760' if r['active'] else
                            ('#ac5818' if r['status']=='席位不一致' else '#79839b')))
        return button

    def show_text(self,title,text):
        d = QDialog(self)
        d.setWindowTitle(title)
        d.resize(530,365)
        col = box(QVBoxLayout,d,18,12)
        col.addWidget(label(title,18,bold=True))
        e = QPlainTextEdit()
        e.setReadOnly(True)
        e.setPlainText(text)
        col.addWidget(e)
        d.exec()

    def events(self):
        self.show_text('连接记录 · 本次打开以来','\n'.join(self.history))

    def details(self,key):
        if key in self.old:
            r = self.old[key]
            self.show_text(r['name'],r['seat']+'   ·   '+r['status']+'\n\n'+r['more'])

    def transfer(self):
        old = self.snapshot['owner']
        target = 1-old
        msg = QMessageBox(self)
        msg.setWindowTitle('切换八位堂手柄')
        msg.setText(f'将所有八位堂 USB 手柄切换给 {NAMES[target]}？')
        msg.setInformativeText('当前游戏中的八位堂输入会中断。目标席位登录后可以使用，北通保持原样。')
        yes = msg.addButton('确认切换',QMessageBox.ButtonRole.AcceptRole)
        cancel = msg.addButton('取消',QMessageBox.ButtonRole.RejectRole)
        msg.setDefaultButton(cancel)
        msg.exec()
        if msg.clickedButton()!=yes:
            return
        if int(FLAG.exists())!=old:
            self.refresh()
            return
        self.busy = True
        self.switch.setEnabled(False)
        self.switch.setText('正在切换…')
        self.job = QProcess(self)
        self.job.finished.connect(lambda code,status: self.done(code,target))
        self.job.errorOccurred.connect(lambda e: self.done(1,target) if e==QProcess.ProcessError.FailedToStart else None)
        self.job.start('/usr/bin/systemctl',['start','8bitdo-seat@'+NAMES[target].lower()+'.service'])

    def done(self,code,target):
        self.busy = False
        ok = code==0 and int(FLAG.exists())==target
        text = '八位堂已分配给 '+NAMES[target] if ok else '切换未完成，请检查会话授权和设备状态'
        self.record(text)
        self.footer.setText(text)
        if not ok:
            QMessageBox.warning(self,'切换未完成',text+'\n'+bytes(self.job.readAllStandardError()).decode(errors='replace')[:240])
        self.job.deleteLater()
        self.refresh()

    def closeEvent(self,e):
        if self.busy:
            self.footer.setText('正在切换，请稍候再关闭。')
            e.ignore()
            return
        self.timer.stop()
        self.worker.wait()
        e.accept()


if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setApplicationName('seat-panel')
    app.setStyle('Fusion')
    app.setDesktopFileName('seat-panel')
    app.setWindowIcon(QIcon(str(ROOT/'seat-panel.svg')))
    app.setFont(QFont('Noto Sans CJK SC'))
    app.setStyleSheet(STYLE)
    panel = Panel()
    panel.show()
    sys.exit(app.exec())
