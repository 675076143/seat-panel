"""Physical IOC input switching from Robin's local Plasma session."""
from contextlib import contextmanager
import select
import socket
import fcntl
import json
import os
from pathlib import Path
import pwd
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from devices import DRM, monitor_name, read

HDMI = 'HDMI-A-1'
DP = 'DP-3'
CODES = {HDMI:'x05', DP:'x08'}


def run(*args):
    return subprocess.run(['/usr/bin/'+args[0],*args[1:]], text=True, capture_output=True,
                          timeout=8, check=True).stdout.strip()


def connector(name):
    ports = list(DRM.glob('card[0-9]*-'+name))
    if len(ports)!=1 or monitor_name(ports[0])!='27M2V-D' or read(ports[0]/'status')!='connected':
        raise RuntimeError(f'未确认 IOC 的 {name} 连接，请检查线缆')
    return ports[0]


def bus(name):
    port = connector(name)
    # DP has an AUX adapter in addition to the GPU's legacy DDC link.
    adapters = list(port.glob('i2c-*')) if name==DP else [(port/'ddc').resolve(strict=True)]
    if len(adapters)!=1 or not adapters[0].name.startswith('i2c-'):
        raise RuntimeError('无法唯一确定 IOC 控制接口')
    return str(int(adapters[0].name[4:]))


def selected(name):
    try:
        return run('ddcutil','getvcp','60','--bus',bus(name),'--terse').split()[-1:] == [CODES[name]]
    except subprocess.CalledProcessError:
        return False


@contextmanager
def display_lock():
    # Both seats can open this installed file without write permission.
    with open(__file__, 'rb') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('另一项显示操作正在进行，请稍后重试') from None
        yield


def drm_event(sock):
    data, origin = sock.recvfrom(65536)
    return origin[0]==0 and b'SUBSYSTEM=drm' in data.split(b'\0')


def wait_quiet(sock, minimum):
    start = last = time.monotonic()
    while True:
        now = time.monotonic()
        if now-start >= 15:
            raise RuntimeError('显示接口持续变化，已停止切换')
        delay = min(start+15-now, max(0, start+minimum-now, last+2-now))
        if not select.select([sock], [], [], delay)[0]:
            if time.monotonic()-last < 2:
                raise RuntimeError("显示接口持续变化，已停止切换")
            return
        if drm_event(sock):
            last = time.monotonic()


def guard(start):
    events = run('journalctl','-b','--since',f'@{start:.6f}','-o','cat','--no-pager',
                 '_COMM=kwin_wayland','+','_TRANSPORT=kernel')
    if events.count('lttpr_caps phy_repeater_cnt') > 1:
        raise RuntimeError('DP 链路反复重新探测，已停止切换')
    if any(msg in events for msg in ('Pageflip timed out','REG_WAIT timeout','dsc2_enable',
                                       'GPU reset begin','flip_done timed out','Pageflip arrived after all',
                                       'amdgpu_job_timedout','[drm] *ERROR* flip_done')):
        raise RuntimeError('检测到显示驱动超时或 DSC 异常，已停止后续操作，请检查连接记录')


def outputs():
    return {o['name']:o for o in json.loads(run('kscreen-doctor','-j'))['outputs']}


def configure(out, enable):
    args = ['kscreen-doctor']
    if enable:
        main = out['DP-1']
        mode = next((m for m in out[HDMI]['modes'] if m['size']==dict(width=3840,height=2160)
                     and abs(m['refreshRate']-60)<.1),None)
        if not mode or main['rotation']!=1 or main['pos']!=dict(x=0,y=0):
            raise RuntimeError('请检查主屏布局和 IOC 的 4K 60 Hz 模式')
        # Keep the DSC primary at its existing origin. Only address the HDMI output.
        x = round(main['size']['width']/main['scale'])
        args += [f'output.{HDMI}.enable',f'output.{HDMI}.mode.{mode["id"]}',
                 f'output.{HDMI}.position.{x},0']
    else:
        args.append(f'output.{HDMI}.disable')
    run(*args)


def check_layout(enabled, main):
    if (read(Path('/run/multiseat-display-mode'))!='shared' or
            read(connector(DP)/'enabled')!='enabled'):
        raise RuntimeError('双席状态或 DP 输出已变化，已停止切换')
    out = outputs()
    if (not out[HDMI]['connected'] or out[HDMI]['enabled'] != enabled or
            read(connector(HDMI)/'enabled') != ('enabled' if enabled else 'disabled') or
            any(main.get(k)!=out['DP-1'].get(k) for k in
                ('connected','enabled','currentModeId','scale','pos','rotation','size','hdr'))):
        raise RuntimeError('显示布局发生变化，已停止继续切换')


def checkpoint(sock, start, enabled, main, minimum=0):
    if minimum:
        wait_quiet(sock, minimum)
    guard(start)
    check_layout(enabled, main)
    guard(start)
    # A DRM event during validation invalidates the snapshot.
    for _ in range(512):
        if not select.select([sock], [], [], 0)[0]:
            return
        if drm_event(sock):
            raise RuntimeError('检查期间显示接口发生变化，已停止切换')
    raise RuntimeError('设备事件过多，无法确认显示状态')


def switch(target, sock):
    start = time.time()-60
    wait_quiet(sock, 2)
    guard(start)
    out = outputs()
    main = out['DP-1']
    if not main['enabled'] or not out[HDMI]['connected'] or read(connector(DP)/'enabled')!='enabled':
        raise RuntimeError('请确认两路 DP 均已启用，且 HDMI 已连接')
    connector(HDMI)
    source = DP if target==HDMI else HDMI
    if selected(source):
        if target==HDMI and not out[HDMI]['enabled']:
            checkpoint(sock,start,False,main)
            configure(out,True)
            checkpoint(sock,start,True,main,6)
        if not selected(source):
            raise RuntimeError('IOC 输入源已变化，已中止。请检查显示器自动选源')
        checkpoint(sock,start,True,main)
        run('ddcutil','setvcp','60','0'+CODES[target],'--bus',bus(source),'--noverify')
        checkpoint(sock,start,True,main,6)
        if not selected(target):
            raise RuntimeError('未确认换源，保留 HDMI。请在 IOC 手动选 DP 后拖回 Ruby')
    elif not selected(target):
        raise RuntimeError('无法读取 IOC 当前输入源，请确认 DDC/CI 已开启、自动选源已关闭')
    if target==DP and out[HDMI]['enabled']:
        if not selected(DP):
            raise RuntimeError('未确认 DP 输入，保留 HDMI')
        checkpoint(sock,start,True,main)
        configure(out,False)
        checkpoint(sock,start,False,main,6)
    elif target==HDMI and not outputs()[HDMI]['enabled']:
        raise RuntimeError('IOC 已选 HDMI 但无输出，请手动选 DP 后再借用')


def protected_switch(target, marker):
    if marker.exists() and float(marker.read_text()) > time.monotonic():
        raise RuntimeError('上次换屏未完成或刚结束，请等待冷却后再试（最长 60 秒）')
    if not run('journalctl','-b','-k','-n','1','--no-pager','-o','json').startswith('{'):
        raise RuntimeError('无法检查内核日志，已取消切换')
    with socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, 15) as sock:
        sock.bind((0,1))
        marker.write_text(str(time.monotonic()+60))
        try:
            switch(target, sock)
        except Exception as exc:
            marker.write_text(str(time.monotonic()+60))
            raise RuntimeError(f'{exc}。已暂停借还 60 秒，请检查 IOC 输入源') from exc
        marker.write_text(str(time.monotonic()+10))


def main(arg):
    if (os.getenv('XDG_SEAT')!='seat0' or pwd.getpwuid(os.getuid()).pw_name!='robin'
            or arg not in ('0','1')):
        raise RuntimeError('请在 Robin 本地桌面拖动 IOC 显示器')
    with display_lock(), open('/run/multiseat-display-mode.lock','r+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if read(Path('/run/multiseat-display-mode'))!='shared':
            raise RuntimeError('旧显示服务仍在管理双屏，请先恢复双席模式')
        protected_switch(HDMI if arg=='0' else DP, Path(os.environ['XDG_RUNTIME_DIR'])/'seat-panel-ioc-until')


if __name__=='__main__':
    try:
        main(sys.argv[1])
    except Exception as exc:
        print(str(exc),file=sys.stderr)
        sys.exit(1)
