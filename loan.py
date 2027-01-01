"""Physical IOC input switching from Robin's local Plasma session."""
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


def guard(start):
    events = run('journalctl','-b','--since',f'@{start:.6f}','-o','cat','--no-pager',
                 '_COMM=kwin_wayland','+','_TRANSPORT=kernel')
    if events.count('lttpr_caps phy_repeater_cnt') > 1:
        raise RuntimeError('DP 链路反复重新探测，已停止切换')
    if any(msg in events for msg in ('Pageflip timed out','REG_WAIT timeout','dsc2_enable',
                                       'GPU reset begin','flip_done timed out')):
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


def settle(start, enabled, main):
    time.sleep(6)
    guard(start)
    out = outputs()
    if (out[HDMI]['enabled'] != enabled or
            read(connector(HDMI)/'enabled') != ('enabled' if enabled else 'disabled') or
            any(main[k]!=out['DP-1'][k] for k in ('enabled','currentModeId','scale','pos'))):
        raise RuntimeError('显示布局发生变化，已停止继续切换')


def switch(target):
    start = time.time()-10
    guard(start)
    out = outputs()
    main = out['DP-1']
    if not main['enabled'] or not out[HDMI]['connected'] or read(connector(DP)/'enabled')!='enabled':
        raise RuntimeError('请确认两路 DP 均已启用，且 HDMI 已连接')
    connector(HDMI)
    source = DP if target==HDMI else HDMI
    if selected(source):
        if target==HDMI and not out[HDMI]['enabled']:
            configure(out,True)
            settle(start,True,main)
        if not selected(source):
            raise RuntimeError('IOC 输入源已变化，已中止。请检查显示器自动选源')
        guard(start)
        run('ddcutil','setvcp','60','0'+CODES[target],'--bus',bus(source),'--noverify')
        settle(start,True,main)
        if not selected(target):
            raise RuntimeError('未确认换源，保留 HDMI。请在 IOC 手动选 DP 后拖回 Ruby')
    elif not selected(target):
        raise RuntimeError('无法读取 IOC 当前输入源，请确认 DDC/CI 已开启、自动选源已关闭')
    if target==DP and out[HDMI]['enabled']:
        guard(start)
        configure(out,False)
        settle(start,False,main)
    elif target==HDMI and not outputs()[HDMI]['enabled']:
        raise RuntimeError('IOC 已选 HDMI 但无输出，请手动选 DP 后再借用')


def main(arg):
    if (os.getenv('XDG_SEAT')!='seat0' or pwd.getpwuid(os.getuid()).pw_name!='robin'
            or arg not in ('0','1')):
        raise RuntimeError('请在 Robin 本地桌面拖动 IOC 显示器')
    with open('/run/multiseat-display-mode.lock','r+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if read(Path('/run/multiseat-display-mode'))!='shared':
            raise RuntimeError('旧显示服务仍在管理双屏，请先恢复双席模式')
        switch(HDMI if arg=='0' else DP)


if __name__=='__main__':
    try:
        main(sys.argv[1])
    except Exception as exc:
        print(str(exc),file=sys.stderr)
        sys.exit(1)
