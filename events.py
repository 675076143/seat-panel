"""Coalesce local hardware and desktop events without watching input contents."""
import socket

from PyQt6.QtCore import QObject, QSocketNotifier, QTimer, pyqtSlot
from PyQt6.QtDBus import QDBusConnection, QDBusMessage


class Events(QObject):
    def __init__(self, backend):
        super().__init__(backend)
        self.delay = QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.timeout.connect(backend.refresh)
        self.enabled = True
        try:
            self.sock = socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM | socket.SOCK_NONBLOCK, 15)
            self.sock.bind((0,1))
            self.watcher = QSocketNotifier(self.sock.fileno(),QSocketNotifier.Type.Read,self)
            self.watcher.activated.connect(self.drain)
        except OSError:
            self.sock = None
        bus = QDBusConnection.systemBus()
        for service,interface,signals in [
            ('org.bluez','org.freedesktop.DBus.ObjectManager',('InterfacesAdded','InterfacesRemoved')),
            ('org.bluez','org.freedesktop.DBus.Properties',('PropertiesChanged',)),
            ('org.freedesktop.login1','org.freedesktop.login1.Manager',('SessionNew','SessionRemoved')),
            ('org.freedesktop.login1','org.freedesktop.DBus.Properties',('PropertiesChanged',))]:
            for signal in signals:
                bus.connect(service,'',interface,signal,self.changed)

    @pyqtSlot(QDBusMessage)
    def changed(self, message):
        if self.enabled and not self.delay.isActive():
            if message.member()=='PropertiesChanged':
                args = message.arguments()
                if len(args)>1 and isinstance(args[1],dict) and not set(args[1]).intersection(
                        ('Connected','Paired','Percentage','LockedHint','ActiveSession','Active','Alias')):
                    return
            self.delay.start(600)

    def drain(self):
        while True:
            try:
                data,origin = self.sock.recvfrom(8192)
            except BlockingIOError:
                return
            except OSError:
                self.watcher.setEnabled(False)
                return
            if self.enabled and origin[0]==0 and any(b'SUBSYSTEM='+kind+b'\0' in data
                    for kind in (b'usb',b'input',b'drm',b'power_supply',b'hidraw')):
                self.delay.start(550)
