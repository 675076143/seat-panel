import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')

import unittest
from unittest.mock import patch

from PyQt6.QtCore import QObject, QPointF, Qt
from PyQt6.QtQuick import QQuickWindow
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from devices import display_name, is_um2
from panel import Backend, load_ui


def inventory(owner=0):
    return dict(owner=owner, sessions=['robin / Wayland', '登录界面'], rows=[
        dict(key='um', name='八位堂', detail='USB 3-2.2', kind='pad', status='已识别',
             seat=f'seat{owner}', active=True, count='12', number='4', more='XInput', um=True),
        dict(key='bt', name='北通', detail='USB 3-2.6', kind='pad', status='已识别',
             seat='seat0', active=True, count='15', number='5', more='XInput', um=False,
             code='20bc:5127', members='bt:20bc:5127:5'),
        dict(key='mouse', name='Mouse', detail='USB 1-2', kind='input', icon='mouse',
             seat='seat1', active=True, status='已连接', number='6', more='usb', um=False,
             code='1532:00ab',members='mouse:1532:00ab:6'),
        dict(key='keys', name='Keyboard', detail='USB 8-2', kind='input', icon='keyboard',
             seat='seat0', active=True, status='已连接', number='7', more='usb', um=False,
             code='abcd:2222',members='keys:abcd:2222:7'),
    ])


def visual(item, name):
    if item.objectName() == name:
        return item
    for child in item.childItems():
        found = visual(child, name)
        if found is not None:
            return found


class TestPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_localized_names(self):
        self.assertIn('雷蛇', display_name('1532:00ab', 'Razer Basilisk V3 Pro'))
        self.assertEqual(display_name('05e3:0610', 'USB2.1 Hub'), 'USB2.1 集线器')
        self.assertEqual(display_name('1234:5678', 'Example'), 'Example')

    def test_keyboard_port(self):
        self.assertIn('V98 Pro', display_name('320f:5088', 'Wireless Gaming Keyboard', '8-5.2'))
        self.assertNotIn('V98', display_name('320f:5088', 'Wireless Gaming Keyboard', '8-5.4'))
        self.assertIn('K75 V2', display_name('3554:fa09', '2.4G Wireless Receiver', '8-5.4'))
        self.assertNotIn('K75', display_name('3554:fa09', '2.4G Wireless Receiver', '8-5.2'))
        self.assertNotIn('K75', display_name('320f:5088', 'Wireless Gaming Keyboard', '8-5.4'))

    def test_device_scope(self):
        port = 'pci-0000:1a:00.4-usb-0:2.2'
        for pid in ('2dc8:3109', '2dc8:310b', '057e:2009'):
            self.assertTrue(is_um2(pid, port))
        for pid in ('20dd:5127', '20bc:5127', '045e:0800'):
            self.assertFalse(is_um2(pid, port))
        self.assertFalse(is_um2('057e:2009', 'other'))

    def setUp(self):
        with patch('panel.scan', return_value=inventory()):
            self.backend = Backend()
            self.backend.stop()
            self.app.processEvents()
        self.engine = load_ui(self.backend)
        self.window = self.engine.rootObjects()[0]
        self.assertIsInstance(self.window, QQuickWindow)
        self.window.resize(1100, 750)
        QTest.qWait(120)

    def tearDown(self):
        self.window.close()
        self.engine.deleteLater()
        self.app.processEvents()

    def point(self, name):
        item = visual(self.window.contentItem(), name)
        self.assertIsNotNone(item, name)
        return item.mapToScene(QPointF(item.width()/2, item.height()/2)).toPoint()

    def drag(self, source, target):
        start, end = self.point(source), self.point(target)
        QTest.mousePress(self.window, Qt.MouseButton.LeftButton, pos=start)
        for i in range(1, 9):
            QTest.mouseMove(self.window, start + (end-start)*(i/8), 12)
        QTest.mouseRelease(self.window, Qt.MouseButton.LeftButton, pos=end)
        QTest.qWait(100)

    def test_physical_display_drag(self):
        dialog = self.window.findChild(QObject,'confirm')
        for owner in (1,0):
            data = inventory()
            data['rows'] = [dict(key='ioc-27m2v',kind='screen',seat=f'seat{owner}',
                physical=True,active=True,name='IOC',detail='DP / HDMI',icon='screen',
                status='使用中',more='')]
            self.backend.update_data(data)
            QTest.qWait(120)
            self.drag('device-ioc-27m2v','seat'+str(1-owner))
            self.assertTrue(dialog.property('visible'))
            self.assertEqual(dialog.property('targetSeat'),1-owner)
            dialog.reject()
            QTest.qWait(200)

    def test_drag_both_directions(self):
        dialog = self.window.findChild(QObject, 'confirm')
        with patch('panel.QProcess') as proc:
            for owner in (0, 1):
                self.backend.update_data(inventory(owner))
                QTest.qWait(100)
                self.drag('device-um', 'seat'+str(1-owner))
                self.assertTrue(dialog.property('visible'))
                self.assertEqual(dialog.property('targetSeat'), 1-owner)
                dialog.reject()
                QTest.qWait(200)
                proc.assert_not_called()

    def test_narrow_drag_and_escape(self):
        self.window.resize(420, 700)
        QTest.qWait(120)
        self.drag('device-um', 'banner')
        dialog = self.window.findChild(QObject, 'confirm')
        self.assertTrue(dialog.property('visible'))
        dialog.reject()
        QTest.qWait(220)
        QTest.mousePress(self.window, Qt.MouseButton.LeftButton, pos=self.point('device-um'))
        pos = self.point('banner')
        QTest.mouseMove(self.window, pos, 20)
        self.assertTrue(self.window.property('dragging'))
        QTest.keyClick(self.window, Qt.Key.Key_Escape)
        QTest.mouseRelease(self.window, Qt.MouseButton.LeftButton, pos=pos)
        self.assertFalse(self.window.property('dragging'))
        self.assertFalse(dialog.property('visible'))

    def test_polling_does_not_replace_rows(self):
        self.backend.update_data(inventory())
        snap = inventory()
        snap['rows'][0]['count'] = '100'
        self.backend.update_data(snap)
        QTest.qWait(60)
        item = visual(self.window.contentItem(), 'device-um')
        self.assertEqual(len(self.backend.history), 1)
        snap = inventory()
        snap['rows'][0]['count'] = '120'
        self.backend.update_data(snap)
        self.assertIs(item, visual(self.window.contentItem(), 'device-um'))
        self.assertIn('USB 请求', self.backend.details('um'))

    def test_keyboard_mouse_and_beitong_drags(self):
        dialog = self.window.findChild(QObject, 'confirm')
        with patch('panel.QProcess') as proc:
            for key, target in [('keys',1),('mouse',0),('bt',1)]:
                self.drag('device-'+key, 'seat'+str(target))
                self.assertTrue(dialog.property('visible'), key)
                self.assertEqual(dialog.property('targetSeat'),target)
                dialog.reject()
                QTest.qWait(170)
            proc.assert_not_called()

    def test_usb_try_and_undo(self):
        with patch('panel.QProcess') as proc, patch.object(self.backend,'refresh'):
            self.backend.transfer('mouse','obsolete',0)
            proc.assert_not_called()
            self.backend.transfer('mouse','mouse:1532:00ab:6',0)
            job=proc.return_value
            job.start.assert_called_once_with('/usr/bin/pkexec',
                ['--disable-internal-agent','/usr/local/libexec/seat-panel-usb','mouse',
                 '1532:00ab','6','0','mouse:1532:00ab:6'])
            job.canReadLine.side_effect=[True,False]
            job.readLine.return_value=b'READY\n'
            self.backend.output()
            QTest.qWait(80)
            dialog=self.window.findChild(QObject,'keep')
            self.assertTrue(dialog.property('visible'))
            dialog.reject()
            job.write.assert_called_once_with(b'undo\n')
            self.backend.done(3)
            self.assertFalse(self.backend.busy)

    def test_restricted_launch(self):
        with patch('panel.QProcess') as proc, patch.object(self.backend,'refresh'):
            self.backend.transfer('keys','keys:abcd:2222:7',1)
            proc.return_value.readAllStandardError.return_value = b'pkexec must be setuid root'
            self.backend.done(127)
            self.assertIn('桌面应用菜单', self.backend.history[0])
            self.assertIn('Keyboard', self.backend.history[1])
            self.assertFalse(self.backend.busy)

    def test_monitor_lifetime(self):
        dialog = self.window.findChild(QObject, "manageDialog")
        dialog.showPage(4)
        QTest.qWait(350)
        self.assertTrue(self.backend.perfTimer.isActive())
        dialog.close()
        QTest.qWait(450)
        self.assertFalse(self.backend.perfTimer.isActive())

    def test_driver_alert(self):
        alert = visual(self.window.contentItem(), 'driverAlert')
        self.assertFalse(alert.property('visible'))
        self.backend.update_data(dict(inventory(),driverAlert='北通 · 当前内核 缺少驱动'))
        QTest.qWait(50)
        self.assertTrue(alert.property('visible'))
        self.backend.update_data(inventory())
        self.assertFalse(alert.property('visible'))

    def test_same_seat(self):
        dialog = self.window.findChild(QObject, 'confirm')
        self.drag('device-um', 'seat0')
        self.assertFalse(dialog.property('visible'))

    def test_confirmation_and_stale_owner(self):
        with patch('panel.FLAG') as flag, patch('panel.QProcess') as process:
            flag.exists.return_value = True
            with patch.object(self.backend, 'refresh'):
                self.backend.transfer('um', '', 1)
            process.assert_not_called()
            flag.exists.return_value = False
            QTest.mouseClick(self.window, Qt.MouseButton.LeftButton, pos=self.point('transfer'))
            QTest.qWait(100)
            dialog = self.window.findChild(QObject, 'confirm')
            self.assertTrue(dialog.property('visible'))
            process.assert_not_called()
            dialog.accept()
            process.return_value.start.assert_called_once_with(
                '/usr/bin/systemctl', ['start','8bitdo-seat@ruby.service'])
            self.backend.job = None

    def test_filter_and_detail(self):
        bar = visual(self.window.contentItem(), 'filters')
        for index in (1, 2, 3, 0):
            bar.setProperty('currentIndex', index)
            QTest.qWait(50)
            self.assertEqual(visual(self.window.contentItem(), 'device-um') is None, index==2)
        QTest.mouseClick(self.window, Qt.MouseButton.LeftButton, pos=self.point('device-um'))
        QTest.qWait(100)
        self.assertTrue(self.window.findChild(QObject,'details').property('visible'))


if __name__ == '__main__':
    unittest.main()
