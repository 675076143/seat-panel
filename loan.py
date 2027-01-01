"""One local virtual monitor. Never configure a physical connector."""
import os
from pathlib import Path
import pwd
import secrets
import select
import socket
import struct
import subprocess
import sys
import time

UNIT = 'seat-panel-loan.service'
ADDRESS = '\0seat-panel-loan-v1'
PORTAL = 'org.freedesktop.portal.Desktop'
ROOT = '/org/freedesktop/portal/desktop'
CAST = 'org.freedesktop.portal.ScreenCast'


def role():
    name = pwd.getpwuid(os.getuid()).pw_name
    seat = os.getenv('XDG_SEAT')
    return {('robin','seat0'): 'borrow', ('Ruby','seat1'): 'offer'}.get((name,seat))


def manage(run, action):
    side = role()
    if not side:
        if action != 'scan':
            raise ValueError('请从本机对应席位操作')
        return {}
    if action == 'return':
        run('systemctl','--user','stop',UNIT)
    elif action == side:
        run('systemd-run','--user','--collect','--unit='+UNIT,
            '--property=PartOf=graphical-session.target','--property=TimeoutStopSec=3',
            '/usr/bin/python3','-I',str(Path(__file__).resolve()),side)
    elif action != 'scan':
        raise ValueError('请从对应席位操作')
    state = run('systemctl','--user','show',UNIT,'-p','ActiveState','--value')
    return dict(side=side, running=state in ('active','activating','deactivating'))


def verify(sock, account):
    _, uid, _ = struct.unpack('3i',sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
    if uid != pwd.getpwnam(account).pw_uid:
        raise PermissionError('连接方与指定席位不符')


def accept(listener, seconds=90):
    end = time.monotonic()+seconds
    while time.monotonic() < end:
        listener.settimeout(max(.01,end-time.monotonic()))
        conn, _ = listener.accept()
        try:
            verify(conn,'robin')
            return conn
        except PermissionError:
            conn.close()
    raise TimeoutError()


def virtual_node(streams):
    if len(streams)!=1 or streams[0][1].get('source_type') != 4:
        raise ValueError('已拒绝共享普通显示器或窗口，请只选择虚拟屏幕')
    return int(streams[0][0])


def capture(bus):
    import dbus
    from gi.repository import GLib
    obj = bus.get_object(PORTAL,ROOT)
    portal = dbus.Interface(obj,CAST)
    props = dbus.Interface(obj,'org.freedesktop.DBus.Properties')
    if not int(props.Get(CAST,'AvailableSourceTypes')) & 4:
        raise RuntimeError('桌面门户不支持虚拟屏幕')

    def request(method,*args,**options):
        token = 'loan'+secrets.token_hex(8)
        sender = bus.get_unique_name()[1:].replace('.','_')
        path = f'{ROOT}/request/{sender}/{token}'
        loop = GLib.MainLoop()
        result = []
        def done(code,data):
            result.extend((code,data))
            loop.quit()
        match = bus.add_signal_receiver(done,'Response','org.freedesktop.portal.Request',
                                        bus_name=PORTAL,path=path)
        try:
            method(*args,dbus.Dictionary(dict(options,handle_token=token),signature='sv'))
            if not result:
                timer = GLib.timeout_add_seconds(60,loop.quit)
                loop.run()
                if result:
                    GLib.source_remove(timer)
        finally:
            match.remove()
        if not result or result[0]:
            raise RuntimeError('虚拟屏幕授权取消或超时')
        return result[1]

    session = dbus.ObjectPath(request(portal.CreateSession,
                              session_handle_token='screen'+secrets.token_hex(8))['session_handle'])
    request(portal.SelectSources,session,types=dbus.UInt32(4),cursor_mode=dbus.UInt32(2))
    node = virtual_node(request(portal.Start,session,'')['streams'])
    return node,portal.OpenPipeWireRemote(session,dbus.Dictionary({},signature='sv')).take()


def sender(node,fd):
    return ['pipewiresrc',f'fd={fd}',f'path={node}','!','videoconvertscale','!',
            'video/x-raw,format=BGRx,width=1920,height=1080,pixel-aspect-ratio=1/1',
            '!','fdsink','fd=1','sync=false']


def viewer():
    return ['fdsrc','fd=0','blocksize=262144','!','rawvideoparse','format=bgrx',
            'width=1920','height=1080','!','waylandsink','fullscreen=true','sync=false']


def borrow(conn):
    import dbus
    from dbus.mainloop.glib import DBusGMainLoop
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    node,fd = capture(bus)
    with subprocess.Popen(['gst-launch-1.0','-q',*sender(node,fd)],
                          stdout=conn,pass_fds=(fd,)) as process:
        os.close(fd)
        while process.poll() is None:
            if select.select([conn],[],[],.4)[0]:
                process.terminate()
                return
        if process.returncode:
            raise RuntimeError('虚拟屏幕传输已停止，请检查 PipeWire 和 GStreamer')


def main(side):
    if not role() or side != role():
        raise PermissionError('席位不匹配')
    with socket.socket(socket.AF_UNIX) as sock:
        if side=='offer':
            sock.bind(ADDRESS)
            sock.listen(1)
            with accept(sock) as conn:
                sock.close()
                subprocess.run(['gst-launch-1.0','-q',*viewer()],stdin=conn,check=True)
        else:
            sock.connect(ADDRESS)
            verify(sock,'Ruby')
            borrow(sock)


if __name__=='__main__':
    try:
        main(sys.argv[1])
    except Exception as exc:
        message = str(exc)
        print(message, file=sys.stderr)
        if isinstance(exc,ConnectionRefusedError):
            message = '请先在 Ruby 的显示管理中允许借屏'
        elif isinstance(exc,TimeoutError):
            message = '等待借屏超时，已取消'
        subprocess.run(['notify-send','席位控制台',message[:180]])
        sys.exit(1)
