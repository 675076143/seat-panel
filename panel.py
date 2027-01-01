"""Logind inventory and seat transfer bridge for the Kirigami window."""
import json
import subprocess
import sys
import time
from collections import deque
from pathlib import Path

from evdev import InputDevice, ecodes
from PyQt6.QtCore import (QObject, QSocketNotifier, QProcess, QThread, QTimer, QUrl,
                          pyqtProperty, pyqtSignal, pyqtSlot)
from PyQt6.QtGui import QIcon
from PyQt6.QtQml import QQmlApplicationEngine
# KDE's desktop Qt Quick Controls style needs QApplication for native style metrics.
from PyQt6.QtWidgets import QApplication

from management import driver_checks
from events import Events
from performance import Sampler
from devices import FLAG, NAMES, scan

ROOT = Path(__file__).resolve().parent


class Reader(QThread):
    result = pyqtSignal(object)

    local_levels = (0, {})
    next_check = 0

    def run(self):
        try:
            snap = scan(self.local_levels)
            if time.monotonic() >= self.next_check:
                self.alert = next((r['title']+' '+r['status'] for r in driver_checks() if not r['ok']), '')
                self.next_check = time.monotonic()+30
            snap['driverAlert'] = self.alert
            self.result.emit(snap)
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
        self.lastCharge = {}
        self.meter = self.watcher = None
        self.deadline = QTimer(self)
        self.deadline.setSingleShot(True)
        self.deadline.timeout.connect(self.finishMeter)
        self.history = deque(maxlen=150)
        self.snapshot = {}
        self.stamp = ''
        self.job = None
        self.stopped = False
        self.desktopData = {}
        self.modePending = False
        self.desktopJob = QProcess(self)
        self.desktopJob.readyReadStandardOutput.connect(self.deskOutput)
        self.desktopJob.finished.connect(self.deskDone)
        self.desktopJob.stateChanged.connect(lambda _: self.deskChanged.emit())
        self.steam = {}
        self.steamJob = QProcess(self)
        self.steamJob.finished.connect(self.steamDone)
        self.steamJob.stateChanged.connect(lambda _: self.steamChanged.emit())
        self.readerJob = QProcess(self)
        self.readerJob.finished.connect(self.batteryDone)
        self.readerJob.errorOccurred.connect(lambda _: self.message.emit("无法运行电量查询"))
        self.readerJob.stateChanged.connect(lambda _: self.pendingChanged.emit())
        self.worker = Reader(self)
        self.worker.result.connect(self.update_data)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.samples = []
        self.sampler = Sampler(self)
        self.sampler.sampled.connect(self.sampled)
        self.perfTimer = QTimer(self)
        self.perfTimer.timeout.connect(self.sample)
        self.events = Events(self)
        self.timer.start(60000 if self.events.sock else 10000)
        self.refresh()

    perfChanged = pyqtSignal()

    @pyqtProperty('QVariantList', notify=perfChanged)
    def metrics(self):
        return self.samples

    def sampled(self, rows):
        self.samples = rows
        self.perfChanged.emit()

    def sample(self):
        if not self.sampler.isRunning():
            self.sampler.start()

    @pyqtSlot(bool)
    def monitoring(self, active):
        if active:
            self.sample()
            self.perfTimer.start(2000)
        else:
            self.perfTimer.stop()

    @pyqtSlot(bool, bool)
    def visibility(self, shown, details):
        if self.stopped:
            return
        self.events.enabled = shown
        if not shown:
            self.timer.stop()
            self.events.delay.stop()
            self.perfTimer.stop()
            return
        self.timer.start(2500 if details else 60000 if self.events.sock else 10000)
        self.refresh()

    deskChanged = pyqtSignal()
    previewMode = pyqtSignal()

    @pyqtProperty('QVariantMap', notify=deskChanged)
    def desk(self):
        return self.desktopData

    @pyqtProperty(bool, notify=deskChanged)
    def deskBusy(self):
        return self.desktopJob.state() != QProcess.ProcessState.NotRunning

    @pyqtSlot(str, str, str, str)
    def manage(self, page, action, key, value):
        if self.deskBusy:
            return
        if self.desktopData.get('page') != page:
            self.desktopData = {'page': page}
        self.desktopData.pop('error', None)
        self.desktopData.pop('note', None)
        self.modePending = action == 'mode'
        self.desktopJob.start('/usr/bin/python3', ['-I', str(ROOT/'management.py'),
                                                   page, action, key, value])
        self.deskChanged.emit()

    def deskOutput(self):
        while self.desktopJob.canReadLine():
            data = bytes(self.desktopJob.readLine()).strip()
            if data == b'TRIAL':
                self.previewMode.emit()
            else:
                try:
                    result = json.loads(data)
                except ValueError:
                    result = {'error': '无法解析桌面服务响应'}
                if result.get('error'):
                    self.desktopData['error'] = result['error']
                else:
                    self.desktopData = dict(result, page=self.desktopData['page'])
                self.deskChanged.emit()

    def deskDone(self, code, status):
        self.deskOutput()
        self.modePending = False
        if code:
            self.desktopData['error'] = '桌面操作意外退出，请重新检查'
        self.deskChanged.emit()

    @pyqtSlot(bool)
    def chooseMode(self, keep):
        if self.modePending and self.deskBusy:
            self.desktopJob.write(b'keep\n' if keep else b'undo\n')
            self.desktopJob.closeWriteChannel()

    @pyqtSlot(str)
    def settings(self, module):
        if module in ('kcm_kscreen','kcm_pulseaudio','kcm_screenlocker'):
            if not QProcess.startDetached('/usr/bin/kcmshell6', [module])[0]:
                self.message.emit('无法打开 KDE 设置')

    steamChanged = pyqtSignal()

    @pyqtProperty('QVariantMap', notify=steamChanged)
    def steamState(self):
        return self.steam

    @pyqtProperty(bool, notify=steamChanged)
    def steamBusy(self):
        return self.steamJob.state() != QProcess.ProcessState.NotRunning

    @pyqtSlot(str, str)
    def steamAction(self, action, appid):
        if not self.steamBusy:
            self.steamJob.start('/usr/bin/python3', ['-I', str(ROOT/'steam_panel.py'), action, appid])

    def steamDone(self, code, status):
        try:
            result = json.loads(bytes(self.steamJob.readAllStandardOutput()))
        except ValueError:
            result = {'error': 'Steam 检查失败，请核对共享工具安装状态'}
        if 'error' in result:
            self.steam['error'] = result['error']
        else:
            self.steam = result
        self.steamChanged.emit()

    @pyqtProperty('QVariantMap', notify=changed)
    def state(self):
        return self.snapshot

    @pyqtProperty('QVariantMap', notify=tick)
    def charge(self):
        return {key: row.get('battery', '') for key, row in self.old.items()}

    @pyqtProperty(int, constant=True)
    def dragDistance(self):
        return QApplication.startDragDistance()

    @pyqtProperty(str, notify=tick)
    def updated(self):
        return self.stamp

    @pyqtProperty(bool, notify=pendingChanged)
    def reading(self):
        return self.readerJob.state() != QProcess.ProcessState.NotRunning

    @pyqtSlot()
    def readBattery(self):
        if not self.busy and not self.reading:
            self.readerJob.start('/usr/local/libexec/seat-panel-battery', [])

    @pyqtSlot()
    def readRestricted(self):
        if not self.busy and not self.reading:
            self.readerJob.start('/usr/bin/pkexec', ['--disable-internal-agent',
                                                      '/usr/local/libexec/seat-panel-battery'])

    def batteryDone(self, code, status):
        raw = bytes(self.readerJob.readAllStandardOutput())
        if code:
            self.message.emit('电量刷新未完成，保留有效期内的读数')
        else:
            try:
                self.worker.local_levels = (time.time(), json.loads(raw))
            except ValueError:
                self.message.emit('无法解析电量读数')
        self.refresh()

    @pyqtProperty(bool, notify=pendingChanged)
    def busy(self):
        return self.job is not None

    @pyqtSlot()
    def refresh(self):
        if not self.stopped and not self.worker.isRunning():
            self.worker.start()

    measured = pyqtSignal(str)

    @pyqtSlot(str)
    def measure(self, key):
        self.cancelMeter()
        row = self.old.get(key, {})
        node = row.get('event')
        if not node:
            self.measured.emit('没有可测速的输入节点')
            return
        try:
            self.meter = InputDevice('/dev/input/' + node)
            if (Path('/sys/class/input') / node).resolve() != row['eventPath']:
                self.cancelMeter()
                self.measured.emit('设备已更换，请刷新')
                return
        except OSError:
            self.cancelMeter()
            self.measured.emit('无法打开设备，请在所属席位重试')
            return
        self.frames = 0
        self.started = time.monotonic()
        self.watcher = QSocketNotifier(self.meter.fd, QSocketNotifier.Type.Read, self)
        self.watcher.activated.connect(self.countFrames)
        self.deadline.start(5000)
        self.measured.emit('测速 5 秒，请持续移动鼠标或摇杆…')

    def countFrames(self):
        if self.meter is None:
            return
        try:
            for event in self.meter.read():
                if event.type != ecodes.EV_SYN:
                    continue
                if event.code == ecodes.SYN_DROPPED:
                    self.cancelMeter()
                    self.measured.emit('出现丢帧，请重新测速')
                    return
                if event.code == ecodes.SYN_REPORT:
                    self.frames += 1
        except BlockingIOError:
            pass
        except OSError:
            self.cancelMeter()
            self.measured.emit('设备已断开或访问权限已变化')

    def finishMeter(self):
        self.countFrames()
        if self.meter is not None:
            rate = self.frames / max(.001, time.monotonic() - self.started)
            self.cancelMeter()
            self.measured.emit(f'平均输入帧率 {rate:.1f} Hz，含静止时间' if self.frames else '未收到输入帧，请移动鼠标或摇杆后重试')

    @pyqtSlot()
    def cancelMeter(self):
        self.deadline.stop()
        if self.watcher is not None:
            self.watcher.setEnabled(False)
            self.watcher.deleteLater()
            self.watcher = None
        if self.meter is not None:
            self.meter.close()
            self.meter = None

    def stop(self):
        self.stopped = True
        if self.modePending:
            self.chooseMode(False)
            self.desktopJob.waitForFinished(30000)
        self.cancelMeter()
        self.timer.stop()
        self.events.enabled = False
        self.events.delay.stop()
        if self.events.sock:
            self.events.watcher.setEnabled(False)
            self.events.sock.close()
        self.perfTimer.stop()
        self.sampler.wait()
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
            if prev is None or prev.get('members') != row.get('members'):
                self.lastCharge.pop(key, None)
            if row.get('battery'):
                self.lastCharge[key] = (row['battery'], now, time.strftime('%H:%M'))
            elif key in self.lastCharge:
                value, seen, stamp = self.lastCharge[key]
                if now - seen < 900:
                    row['battery'] = '上次 ' + value.split()[0]
                    row['more'] += f'\n上次看到电量  {value}（{stamp}）'
                else:
                    del self.lastCharge[key]
            current[key] = row
            row['time'] = now
            if prev is None:
                if self.old:
                    self.record(f"{key}  {row['name']}  接入")
            elif prev.get('number') != row.get('number') or prev['name'] != row['name']:
                self.record(f"{key}  {prev['name']} → {row['name']}  重新连接")
            elif row['seat'] != prev['seat'] or row['active'] != prev['active']:
                self.record(f"{row['name']}  {row['seat']}  {row['status']}")
            if (prev and prev.get('number') == row.get('number') and
                    row.get('count', '').isdigit() and prev.get('count', '').isdigit()):
                rate = (int(row['count']) - int(prev['count'])) / max(.01, now - prev['time'])
                row['more'] = f'USB 请求约 {max(0, rate):.0f} 次/秒（全部接口）\n' + row['more']
                if row['kind'] == 'pad' and row['active']:
                    row['status'] = '传输中' if rate > 0 else '已识别'
        for key in self.old.keys() - current.keys():
            self.lastCharge.pop(key, None)
            self.record(f"{key}  {self.old[key]['name']}  断开")
        if not self.snapshot:
            self.record('开始监测本次会话')
        self.old = current
        # Exclude counters so a polling tick cannot destroy a focused or dragged row.
        rows = [{k: v for k, v in r.items() if k not in ('time', 'count', 'more', 'battery', 'eventPath')}
                for r in snap['rows']]
        pads = [r for r in rows if r.get('um')]
        owner = snap['owner']
        state = dict(driverAlert=snap.get('driverAlert',''), rows=rows, sessions=snap['sessions'], owner=owner, names=list(NAMES),
                     attached=bool(pads),
                     mismatch=any(r['seat'] != f'seat{owner}' or r['status'] == '席位不一致'
                                  for r in pads))
        if self.snapshot != state:
            self.snapshot = state
            self.changed.emit()
        self.stamp = time.strftime('%H:%M:%S')
        self.tick.emit()

    trial = pyqtSignal(str)
    settled = pyqtSignal()

    @pyqtSlot(str, str, int)
    def transfer(self, key, members, target):
        if self.busy or target not in (0, 1) or not self.snapshot:
            return
        row = self.old.get(key)
        if key == '@8bitdo':
            row = dict(name='八位堂 USB', um=True, seat='seat' + str(self.snapshot['owner']))
        if (not row or row.get('members', '') != members or row['seat'] == f'seat{target}'
                or (row.get('um') and target == int(FLAG.exists()))):
            self.message.emit('设备或归属已变化，请刷新后重试')
            self.refresh()
            return
        if key == 'ioc-27m2v' and row.get('physical'):
            program = '/usr/bin/python3'
            args = ['-I', str(ROOT/'loan.py'), str(target)]
        elif row.get('um'):
            program = '/usr/bin/systemctl'
            args = ['start', f'8bitdo-seat@{NAMES[target].lower()}.service']
        elif row.get('code') and members:
            program = '/usr/bin/pkexec'
            args = ['--disable-internal-agent', '/usr/local/libexec/seat-panel-usb',
                    key, row['code'], row['number'], str(target), members]
        else:
            self.message.emit('显示输出由显卡管理，不能单独分席')
            return
        self.target = target
        self.moving = row
        self.awaiting = False
        job = self.job = QProcess(self)
        self.pendingChanged.emit()
        job.finished.connect(lambda code, status: self.done(code))
        job.errorOccurred.connect(
            lambda err: self.done(-1) if err == QProcess.ProcessError.FailedToStart else None)
        job.readyReadStandardOutput.connect(self.output)
        job.start(program, args)

    def output(self):
        while self.job and self.job.canReadLine():
            if bytes(self.job.readLine()).strip() == b'READY' and not self.moving.get('um'):
                self.awaiting = True
                self.trial.emit(self.moving['name'])
                self.refresh()

    @pyqtSlot(bool)
    def decide(self, keep):
        if self.job and self.awaiting:
            self.awaiting = False
            self.job.write(b'keep\n' if keep else b'undo\n')
            self.job.closeWriteChannel()

    def done(self, code):
        if not self.job:
            return
        ok = code == 0 and (not self.moving.get('um') or int(FLAG.exists()) == self.target)
        if ok:
            text = f"{self.moving['name']} 已分配给 {NAMES[self.target]}"
        elif code == 3:
            text = '已撤回，恢复原分配'
        else:
            error = bytes(self.job.readAllStandardError()).decode(errors='replace').strip()
            if self.moving.get('physical'):
                text = error[-180:] or '物理换源未完成，请检查 IOC 输入'
            elif 'pkexec must be setuid root' in error:
                text = '当前环境无法启动授权，请从桌面应用菜单重新打开席位控制台'
            elif code == 126:
                text = '已取消授权，设备未切换'
            elif code == 127:
                text = '无法取得授权，请检查桌面认证代理'
            else:
                text = '切换未完成，请查看连接记录'
            self.record(f"{self.moving['name']} → {NAMES[self.target]}（退出码 {code}） {error[-320:]}")
        self.record(text)
        self.job.deleteLater()
        self.job = None
        self.awaiting = False
        self.settled.emit()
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
    batteryTimer = QTimer(backend)
    batteryTimer.timeout.connect(lambda: backend.readBattery() if backend.events.enabled else None)
    batteryTimer.start(600_000)
    backend.readBattery()
    sys.exit(app.exec())
