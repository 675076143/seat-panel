"""Desktop operations run as the signed-in user, never as the other seat."""
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import time

AUDIO = ('pipewire.service', 'pipewire-pulse.service', 'wireplumber.service')
TIMERS = ('steam-seat-library-permissions.timer', 'steam-seat-auto-share.timer')


def run(*args, timeout=5):
    proc = subprocess.run(['/usr/bin/'+args[0], *args[1:]], text=True, capture_output=True,
                          timeout=timeout)
    if proc.returncode:
        raise RuntimeError(proc.stderr.strip()[-230:] or f'{args[0]} 执行失败')
    return proc.stdout.strip()


def fields(text):
    return dict(line.split('=', 1) for line in text.splitlines() if '=' in line)


def audio():
    default = run('pactl', 'get-default-sink')
    sinks = json.loads(run('pactl','-f','json','list','sinks'))
    outputs = []
    for s in sinks:
        values = [ch['value'] for ch in s['volume'].values()]
        outputs.append(dict(key=s['name'], index=s['index'], title=s['description'],
                            default=s['name']==default, muted=s['mute'],
                            volume=round(100*max(values, default=0)/65536),
                            playing=s['state']=='RUNNING'))
    streams = []
    for s in json.loads(run('pactl','-f','json','list','sink-inputs')):
        props = s['properties']
        streams.append(dict(key=str(s['index']), title=props.get('application.name') or
                            props.get('media.name') or '播放流', sink=s['sink']))
    return dict(outputs=outputs, streams=streams)


def audio_action(action, key, value):
    data = audio()
    if action == 'scan':
        return data
    sink = value if action == 'route' else key
    if not any(item['key']==sink for item in data['outputs']):
        raise ValueError('音频输出已断开，请刷新')
    if action == 'route' and any(s['key']==key for s in data['streams']):
        run('pactl','move-sink-input',key,sink)
    elif action == 'default':
        run('pactl','set-default-sink',sink)
    elif action == 'mute' and value in ('0','1'):
        run('pactl','set-sink-mute',sink,value)
    elif action == 'volume' and value.isdecimal() and 0 <= int(value) <= 100:
        run('pactl','set-sink-volume',sink,value+'%')
    else:
        raise ValueError('音频参数已失效，请刷新')
    return audio()


def displays():
    outputs = []
    for item in json.loads(run('kscreen-doctor','-j'))['outputs']:
        if not item['connected']:
            continue
        modes = []
        current = str(item.get('currentModeId',''))
        for m in item['modes']:
            size = m['size']
            label = f"{size['width']} × {size['height']}  ·  {m['refreshRate']:.2f} Hz"
            modes.append(dict(key=str(m['id']), title=label))
        outputs.append(dict(key=item['name'], enabled=item['enabled'], modes=modes, current=current,
                            scale=round(item['scale']*100), hdr=bool(item.get('hdr'))))
    return dict(outputs=outputs)


def set_mode(port, mode):
    if not re.fullmatch('[a-zA-Z0-9_-]+', port) or not mode.isdecimal():
        raise ValueError('不支持的显示模式')
    run('kscreen-doctor',f'output.{port}.mode.{mode}',timeout=8)


def trial(port, mode, confirm):
    output = next((o for o in displays()['outputs'] if o['key']==port and o['enabled']), None)
    if not output or not {mode, output['current']} <= {m['key'] for m in output['modes']}:
        raise ValueError('屏幕或模式已变化，请刷新')
    old = output['current']
    if old == mode:
        return '已在使用此模式'
    keep = False
    try:
        set_mode(port, mode)
        check = next((o for o in displays()['outputs'] if o['key']==port), None)
        if not check or not check['enabled'] or check['current'] != mode:
            raise RuntimeError('桌面未应用所选模式')
        keep = confirm()
    finally:
        if not keep:
            set_mode(port, old)
    return '已保留显示模式' if keep else '已请求恢复原显示模式'


def wait_choice():
    print('TRIAL', flush=True)
    return bool(select.select([sys.stdin],[],[],15)[0]) and os.read(0,8)==b'keep\n'


def session_info():
    rows = []
    counters = []
    for index, owner in enumerate(('Robin','Ruby')):
        seat = 'seat'+str(index)
        session = run('loginctl','show-seat',seat,'-p','ActiveSession','--value')
        row = dict(key=session, title=owner, seat=seat, active=False, local=False,
                   subtitle='暂无活动会话', usage='')
        if session:
            info = fields(run('loginctl','show-session',session,'-p','User','-p','Name','-p','Seat',
                              '-p','State','-p','Class','-p','Type','-p','Timestamp','-p','LockedHint'))
            uid = info.get('User','')
            if info.get('Class')=='user' and uid.isdecimal() and info.get('Seat')==seat:
                locked = info.get('LockedHint') == 'yes'
                row.update(active=True, local=int(uid)==os.getuid(), locked=locked,
                           subtitle=' · '.join([info['Name'],info['Type'], '已锁定' if locked else '活动中']),
                           since=info.get('Timestamp',''))
                group = Path('/sys/fs/cgroup/user.slice')/f'user-{uid}.slice'
                try:
                    memory = int((group/'memory.current').read_text())/1024**3
                    tasks = (group/'pids.current').read_text().strip()
                    row['usage'] = f'用户内存 {memory:.1f} GiB   ·   {tasks} 个任务'
                    counter = group/'cpu.stat'
                    counters.append((row, counter, int(counter.read_text().split()[1]), time.monotonic()))
                except (OSError,ValueError):
                    pass
            else:
                row['subtitle'] = '登录界面'
        rows.append(row)
    if counters:
        time.sleep(.25)
    for row, path, start, stamp in counters:
        try:
            used = int(path.read_text().split()[1]) - start
            percent = max(0, used) / (time.monotonic()-stamp) / 10000
            row['usage'] += f'   ·   CPU {percent:.1f}%'
        except (OSError,ValueError,IndexError):
            pass
    return dict(rows=rows)


def sessions(action, key):
    data = session_info()
    if action == 'lock':
        if not any(s['key']==key and s['local'] and not s['locked'] for s in data['rows']):
            raise ValueError('只能锁定当前用户的活动桌面')
        run('loginctl','lock-session',key)
        time.sleep(.4)
        return dict(session_info(), note='已请求锁定当前桌面')
    return data


def driver_checks(root=Path('/'), current=None):
    current = current or os.uname().release
    modules = root/'usr/lib/modules'
    targets = [current]
    for folder in modules.glob('*-cachyos'):
        if (folder.name != current and (folder/'vmlinuz').is_file()
                and re.fullmatch(r'[0-9.]+-[0-9]+-cachyos', folder.name)):
            targets.append(folder.name)
    rows = []
    for target in targets:
        if target == current and len(targets)>1 and not (modules/current).is_dir():
            continue
        live = target == current
        title = '北通 · ' + ('当前内核' if live else '已安装内核')
        status = '缺少驱动'
        reason = '检查对应内核头文件和 xpad-beitong 的 DKMS 构建日志。'
        ok = False
        try:
            expected = root/'var/lib/dkms/xpad-beitong'
            copies = list(expected.glob(f'*/{target}/x86_64/module/xpad.ko*'))
            if copies:
                path = Path(run('modinfo','-k',target,'-n','xpad',timeout=2))
                version = run('modinfo','-F','srcversion',str(path),timeout=2)
                if (path.parent.name != 'dkms' or not version or
                        not any(run('modinfo','-F','srcversion',str(p),timeout=2)==version for p in copies)):
                    status = '驱动未生效'
                    reason = '系统选用的 xpad 与北通 DKMS 构建结果不符，请检查模块优先级。'
                elif live and (root/'sys/module/xpad').exists():
                    loaded = (root/'sys/module/xpad/srcversion').read_text().strip()
                    ok = loaded == version
                    status = '已加载' if ok else '运行版本不符'
                    reason = '' if ok else '当前 xpad 与磁盘版本不同。保存工作并确认两个席位空闲后再重启。'
                else:
                    ok, status, reason = True, '已就绪', ''
        except (OSError,RuntimeError,subprocess.TimeoutExpired):
            status, reason = '无法核验', '检查 modinfo、模块索引及 DKMS 安装状态。'
        rows.append(dict(title=title, status=status, ok=ok, fix=False,
                         reason=(target+'  '+reason).strip()))
    return rows


def diagnostics(action, key):
    if action == 'start':
        if key not in AUDIO:
            raise ValueError('不允许操作此服务')
        run('systemctl','--user','start',key)
    rows = driver_checks()
    units = [(s,True) for s in AUDIO] + [(s,False) for s in TIMERS]
    if os.getuid()==1001:
        units.append(('steam-seat-library-sync.service',True))
    for unit, local in units:
        args = ['systemctl'] + (['--user'] if local else [])
        try:
            state = fields(run(*args,'show',unit,'-p','ActiveState','-p','Result','-p','LoadState'))
            active = state.get('ActiveState')
            ok = active=='active' or (unit.endswith('sync.service') and state.get('Result')=='success'
                                      and state.get('LoadState')=='loaded')
            status = '正常' if ok else '未安装' if state.get('LoadState')!='loaded' else '启动失败' if active=='failed' else '未运行'
            rows.append(dict(title=unit, key=unit, ok=ok, status=status,
                             fix=unit in AUDIO and not ok and state.get('LoadState')=='loaded'))
        except (OSError,RuntimeError,subprocess.TimeoutExpired):
            rows.append(dict(title=unit, ok=False, status='无法查询', fix=False))
    for title, probe in [('音频输出',audio),('显示输出',displays)]:
        try:
            count = sum(o.get('enabled',True) for o in probe()['outputs'])
            rows.append(dict(title=title, ok=count>0, status=f'{count} 个可用', fix=False))
        except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
            rows.append(dict(title=title,ok=False,status='无法连接',reason=str(exc)[:160],fix=False))
    try:
        failed = run('systemctl','--user','--failed','--plain','--no-legend','--no-pager')
        seen = {u for u,_ in units}
        steam_failures = []
        for line in failed.splitlines():
            if line.split() and re.fullmatch(r'app-steam@[0-9a-f]+\.service', line.split()[0]):
                steam_failures.append(line.split()[0])
                continue
            if line.split() and line.split()[0] not in seen:
                rows.append(dict(title=line.split()[0],status='用户服务失败',ok=False,fix=False))
        if steam_failures:
            rows.append(dict(title='Steam 启动记录', unit=steam_failures[0], ok=False, fix=False,
                             status=f'{len(steam_failures)} 条历史失败',
                             reason='历史启动记录可能在恢复后保留。用下方 Steam 检查查看当前状态。'))
    except (OSError,RuntimeError,subprocess.TimeoutExpired):
        rows.append(dict(title='用户服务',status='无法检查',ok=False,fix=False))
    for row in rows:
        unit = row.get('unit',row['title'])
        if row['ok'] or not unit.endswith(('.service','.timer')):
            continue
        if unit in TIMERS:
            row['reason'] = '系统共享任务异常，请在 Steam 游戏共享中检查登记和权限。'
            continue
        if not re.fullmatch(r'[A-Za-z0-9_.@:-]+', unit):
            continue
        row['key'] = unit
        row['inspect'] = True
        if action=='logs' and key==unit:
            try:
                row['reason'] = run('journalctl','--user','-b','--no-pager','-o','cat',
                                    '-n','6','--unit='+unit)[-900:] or '本次启动暂无日志'
            except (OSError,RuntimeError,subprocess.TimeoutExpired):
                row['reason'] = '无法读取此用户服务日志'
    return dict(rows=sorted(rows,key=lambda r:r['ok']))


def perform(page, action, key, value):
    if page=='audio':
        return audio_action(action,key,value)
    if page=='display':
        note = ''
        if action=='mode':
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from loan import display_lock
            with display_lock():
                note = trial(key,value,wait_choice)
        return dict(displays(),note=note)
    if page=='sessions':
        return sessions(action,key)
    if page=='health':
        return diagnostics(action,key)
    raise ValueError('未知管理页面')


if __name__=='__main__':
    try:
        print(json.dumps(perform(*sys.argv[1:])))
    except Exception as exc:
        print(json.dumps(dict(error=str(exc)[-280:])))
