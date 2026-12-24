"""Read local shared-library state and invoke only existing seat operations."""
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

CONFIG = Path('/etc/steam-seat-library.json')
RUNTIME = Path('/run/steam-seat-library')
ENGINE = Path('/usr/local/libexec/steam-seat-library.py')


def load_engine():
    spec = importlib.util.spec_from_file_location('seat_engine', ENGINE)
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    return engine


def readable(acl):
    entries = dict(line.rsplit(':', 1) for line in acl.splitlines() if ':' in line)
    if 'user:1001' in entries:
        return 'r' in entries['user:1001'] and 'r' in entries.get('mask:', '')
    return 'r' in entries.get('other:', '')


def check_acl(path, fd=None):
    if os.getuid() == 1001:
        return os.access(path, os.R_OK)
    raw = subprocess.check_output(['/usr/bin/getfacl', '-cnE', '--', str(path)],
                                  pass_fds=() if fd is None else (fd,), text=True,
                                  stderr=subprocess.DEVNULL, timeout=3)
    return readable(raw)


def repair(c, appid):
    if os.getuid() != 1000 or not re.fullmatch('[0-9]+', appid):
        raise ValueError('请由 Robin 修复已登记游戏')
    if not any(item['appid'] == appid for item in c['apps']):
        raise ValueError('未登记的游戏')
    path = Path(c['owner_apps']) / f'appmanifest_{appid}.acf'
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        st = os.fstat(fd)
        if st.st_uid != 1000 or not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
            raise ValueError('清单文件归属异常，未修改')
        pinned = f'/proc/self/fd/{fd}'
        if not check_acl(pinned, fd):
            subprocess.run(['/usr/bin/setfacl', '-m', 'u:1001:r--', pinned],
                           pass_fds=(fd,), check=True, timeout=5)
        if not check_acl(pinned, fd) or not path.samefile(pinned):
            raise ValueError('清单发生变化，请重新检查')
    finally:
        os.close(fd)


def snapshot(c, engine):
    owner = os.getuid() == 1000
    ruby = engine.running(1001)
    def state(name):
        try:
            return json.loads((RUNTIME/name).read_text())
        except (ValueError, OSError):
            return {}
    ready = state('ready.json')
    auto = state('auto-share.json')
    rows = []
    for item in c['apps']:
        appid = item['appid']
        src = Path(c['owner_apps']) / f'appmanifest_{appid}.acf'
        fix = False
        try:
            if not src.is_file():
                label = '源清单缺失'
            elif not check_acl(src):
                label, fix = 'Ruby 无法读取清单', owner
            elif not owner and not (Path(c['replica_apps'])/src.name).is_file():
                label = 'Ruby 未安装'
            else:
                manifest = engine.state(src)
                if not engine.completed(manifest):
                    label = '等待 Robin 更新'
                elif ready.get(appid) != engine.identity(manifest):
                    label = '等待权限准备'
                else:
                    label = '共享源就绪'
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            label = '清单检查失败'
        rows.append(dict(title=item['name'], appid=appid, status=label, fix=fix))
    for group, label in [('deferred','待 Ruby 退出后共享'), ('blocked','需检查存档隔离')]:
        for game in auto.get(group, []):
            rows.append(dict(title='AppID '+game['appid'], appid=game['appid'],
                             status=label, fix=False, reason=game.get('reason','')[-220:]))
    rows.sort(key=lambda r: (not r['fix'], r['status']=='共享源就绪', r['title'].casefold()))
    return dict(rows=rows, owner=owner, running=ruby, registered=len(c['apps']),
                issues=sum(r['status']!='共享源就绪' for r in rows),
                automatic=bool(auto), network=active('steam-seat-network.service') if not owner else '')


def active(unit):
    return subprocess.run(['systemctl','--user','is-active',unit], capture_output=True,
                          text=True, timeout=4).stdout.strip()


def perform(action, appid):
    engine = load_engine()
    c = engine.readconfig()
    note = ''
    if action == 'repair':
        repair(c, appid)
        note = '已核对并恢复该清单的只读权限'
    elif action == 'sync' and os.getuid() == 1001:
        result = engine.sync(c)
        if result['stage'] == 'client_running':
            note = '请先正常退出 Ruby Steam，再同步'
        else:
            note = f"同步完成，更新 {len(result['updated'])} 项，跳过 {sum(len(result[k]) for k in ('missing','pending','unavailable'))} 项"
    elif action == 'share' and os.getuid() == 1000:
        if engine.running(1001):
            raise ValueError('请等 Ruby 正常退出 Steam 后再扫描')
        subprocess.run(['/usr/bin/systemctl','start','steam-seat-auto-share.service'],check=True,timeout=610)
        note = '共享扫描完成，请查看登记和待处理项'
    elif action == 'launch' and os.getuid() == 1001:
        if engine.running(1001):
            note = 'Ruby Steam 已在运行'
        else:
            subprocess.run(['/usr/local/bin/steam'],stdout=subprocess.DEVNULL,check=True,timeout=90)
            note = '已提交启动请求，请稍后刷新进程状态'
    elif action != 'scan':
        raise ValueError('此操作不适用于当前席位')
    return dict(snapshot(c,engine), note=note)


if __name__ == '__main__':
    try:
        print(json.dumps(perform(*sys.argv[1:])))
    except Exception as exc:
        print(json.dumps(dict(error=str(exc)[-240:])))
