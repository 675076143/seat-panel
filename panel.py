"""Logind inventory and seat transfer bridge for the Kirigami window."""
import subprocess
import sys
import time
from collections import deque
from pathlib import Path

from PyQt6.QtCore import (QObject, QProcess, QThread, QTimer, QUrl,
                          pyqtProperty, pyqtSignal, pyqtSlot)
from PyQt6.QtGui import QIcon
from PyQt6.QtQml import QQmlApplicationEngine
# KDE's desktop Qt Quick Controls style needs QApplication for native style metrics.
from PyQt6.QtWidgets import QApplication

from devices import FLAG, NAMES, scan

ROOT = Path(__file__).resolve().parent


class Reader(QThread):
    result = pyqtSignal(object)

    def run(self):
        try:
            self.result.emit(scan())
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            self.result.emit(str(error))


class Backend(QObject):
    changed = pyqtSignal()
    tick = pyqtSignal()
    pendingChanged = pyqtSignal()
    message = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.old = {}
        self.history = deque(maxlen=150)
        self.snapshot = {}
        self.stamp = ''
        self.job = None
        self.worker = Reader(self)
        self.worker.result.connect(self.update_data)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(2500)
        self.refresh()

    @pyqtProperty('QVariantMap', notify=changed)
    def state(self):
        return self.snapshot

    @pyqtProperty(int, constant=True)
    def dragDistance(self):
        return QApplication.startDragDistance()

    @pyqtProperty(str, notify=tick)
    def updated(self):
        return self.stamp

    @pyqtProperty(bool, notify=pendingChanged)
    def busy(self):
        return self.job is not None

    @pyqtSlot()
    def refresh(self):
        if not self.worker.isRunning():
            self.worker.start()

    def stop(self):
        self.timer.stop()
        self.worker.wait()

    @pyqtSlot(str, result=str)
    def details(self, key):
        if not key:
            return '\n'.join(self.history)
        row = self.old.get(key)
        if not row:
            return '设备已断开'
        return f"{row['seat']}   ·   {row['status']}\n\n{row['more']}"

    def record(self, text):
        self.history.appendleft(time.strftime('%H:%M:%S') + '    ' + text)

    def update_data(self, snap):
        if isinstance(snap, str):
            self.stamp = '读取失败 · 将重试'
            self.tick.emit()
            return
        now = time.monotonic()
        current = {}
        for row in snap['rows']:
            key = row['key']
            prev = self.old.get(key)
            current[key] = row
            row['time'] = now
            if prev is None:
                if self.old:
                    self.record(f"{key}  {row['name']}  接入")
            elif prev.get('number') != row.get('number') or prev['name'] != row['name']:
                self.record(f"{key}  {prev['name']} → {row['name']}  重新连接")
            elif row['seat'] != prev['seat'] or row['active'] != prev['active']:
                self.record(f"{row['name']}  {row['seat']}  {row['status']}")
            elif row['kind'] == 'pad' and row['count'].isdigit() and prev['count'].isdigit():
                rate = (int(row['count']) - int(prev['count'])) / max(.01, now - prev['time'])
                row['more'] += f'\nUSB 请求约 {max(0, rate):.0f} 次/秒（含轮询，不代表按键次数）'
                if row['active']:
                    row['status'] = '传输中' if rate > 0 else '已识别'
        for key in self.old.keys() - current.keys():
            self.record(f"{key}  {self.old[key]['name']}  断开")
        if not self.snapshot:
            self.record('开始监测本次会话')
        self.old = current
        # Exclude counters so a polling tick cannot destroy a focused or dragged row.
        rows = [{k: v for k, v in r.items() if k not in ('time', 'count', 'more')}
                for r in snap['rows']]
        pads = [r for r in rows if r.get('um')]
        owner = snap['owner']
        state = dict(rows=rows, sessions=snap['sessions'], owner=owner, names=list(NAMES),
                     attached=bool(pads),
                     mismatch=any(r['seat'] != f'seat{owner}' or r['status'] == '席位不一致'
                                  for r in pads))
        if self.snapshot != state:
            self.snapshot = state
            self.changed.emit()
        self.stamp = time.strftime('%H:%M:%S')
        self.tick.emit()

    @pyqtSlot(int)
    def transfer(self, target):
        if self.busy or target not in (0, 1) or not self.snapshot:
            return
        if target == self.snapshot['owner'] or target == int(FLAG.exists()):
            self.message.emit('席位已更新，请检查当前归属')
            self.refresh()
            return
        job = self.job = QProcess(self)
        self.pendingChanged.emit()
        job.finished.connect(lambda code, status: self.done(target, code == 0))
        job.errorOccurred.connect(
            lambda err: self.done(target, False) if err == QProcess.ProcessError.FailedToStart else None)
        job.start('/usr/bin/systemctl', ['start', f'8bitdo-seat@{NAMES[target].lower()}.service'])

    def done(self, target, success):
        ok = success and int(FLAG.exists()) == target
        text = f'八位堂已分配给 {NAMES[target]}' if ok else '切换未完成，请检查会话授权和设备状态'
        self.record(text)
        if not ok:
            self.record(bytes(self.job.readAllStandardError()).decode(errors='replace')[:240])
        self.job.deleteLater()
        self.job = None
        self.pendingChanged.emit()
        self.message.emit(text)
        self.refresh()


def load_ui(backend):
    engine = QQmlApplicationEngine()
    engine.setInitialProperties({'backend': backend})
    engine.load(QUrl.fromLocalFile(str(ROOT / 'Main.qml')))
    if not engine.rootObjects():
        backend.stop()
        raise RuntimeError('无法加载席位控制台，请检查 Kirigami 和 Qt Quick Controls')
    return engine


if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setApplicationName('seat-panel')
    app.setDesktopFileName('seat-panel')
    app.setWindowIcon(QIcon(str(ROOT / 'seat-panel.svg')))
    backend = Backend()
    app.aboutToQuit.connect(backend.stop)
    engine = load_ui(backend)
    sys.exit(app.exec())
