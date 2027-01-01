"""Read-only hardware inventory. No input devices are opened."""
from collections import defaultdict
from pathlib import Path
import subprocess
import json
import os
import time

USB = Path('/sys/bus/usb/devices')
DRM = Path('/sys/class/drm')
INPUT = Path('/sys/class/input')
NAMES = ('Robin', 'Ruby')
FLAG = Path('/etc/udev/seat-panel-8bitdo-ruby')


USB_NAMES = {
    '1532:00ab': '雷蛇 巴塞利斯蛇 V3 专业版',
    '373b:1216': 'ATK NK 无线鼠标接收器',
    '3837:60c6': '迈从 K20 GT 桌面音箱',
    '320f:5088': '无线游戏键盘',
    '3554:fa09': 'CX 2.4G 无线接收器',
    '045e:0800': '微软 微型无线收发器 v2.0',
    '1462:7d67': '微星 神光同步灯效控制器',
    '0db0:3130': 'USB 音频设备',
    '0e8d:0616': '联发科 蓝牙适配器',
}


def display_name(code, product, port=''):
    # These receiver IDs are shared across models. Match the local ports too.
    if (port, code) == ('8-5.2', '320f:5088'):
        return 'VGN V98 Pro 无线键盘'
    if (port, code) == ('8-5.4', '3554:fa09'):
        return '珂芝 K75 V2 无线键盘'

    if product.endswith(' Hub') or product.endswith(' Hub [MTT]'):
        return product.replace(' Hub', ' 集线器')
    return USB_NAMES.get(code, product)


def read(p):
    try:
        return p.read_text().strip()
    except OSError:
        return ''


def query(*args):
    return subprocess.run(args, text=True, capture_output=True, timeout=3).stdout


def sessions():
    result = []
    for seat in ('seat0', 'seat1'):
        active = query('loginctl', 'show-seat', seat, '-p', 'ActiveSession', '--value').strip()
        if not active:
            result.append('无活动会话')
            continue
        props = query('loginctl', 'show-session', active, '-p', 'Name', '-p', 'Class', '-p', 'Type', '-p', 'LockedHint')
        data = dict(line.split('=', 1) for line in props.splitlines() if '=' in line)
        state = '登录界面' if data.get('Class') == 'greeter' else data.get('Name', '未知')
        if data.get('LockedHint') == 'yes':
            state += ' · 已锁定'
        result.append(state + '  /  ' + data.get('Type', '').capitalize())
    return result


def properties(paths):
    rows = {}
    raw = query('udevadm', 'info', '-q', 'property', *map(str, paths))
    for line in raw.splitlines():
        key, sep, val = line.partition('=')
        if key == 'DEVPATH':
            row = rows[Path('/sys' + val)] = {}
        elif sep and rows:
            row[key] = val
    return rows


MONITOR_NAMES = {
    '27C2A Pro': 'TCL 27C2A Pro',
    '27M2V-D': '联合创新 INNOCN 27M2V-D',
    'SAMSUNG': '三星 HDMI 设备',
}


def merge_ioc(rows):
    pair = {r['key'].split('-',1)[1]:r for r in rows
            if r['kind']=='screen' and r.get('original')=='27M2V-D'}
    dp, hdmi = pair.get('DP-3'), pair.get('HDMI-A-1')
    if not dp or not hdmi or dp['seat']!='seat1' or hdmi['seat']!='seat0':
        return
    live = hdmi if hdmi['active'] else dp
    rows.remove(hdmi)
    dp.update(key='ioc-27m2v', seat=live['seat'], active=live['active'],
              physical=os.getenv('XDG_SEAT')=='seat0', detail='DP-3  ·  HDMI-A-1',
              status='HDMI 已启用' if hdmi['active'] else dp['status'],
              more='显示归属按 HDMI 输出是否启用判断。请在 Robin 拖动切换。\n'+
                   'Ruby 使用核显 DP，Robin 使用独显 HDMI。请关闭显示器自动选源并开启 DDC/CI。')


def monitor_name(port):
    try:
        data = (port / 'edid').read_bytes()
    except OSError:
        return ''
    for i in range(54, 126, 18):
        if data[i:i+4] == bytes.fromhex('000000fc'):
            return data[i+5:i+18].decode('ascii', 'ignore').strip(' \0\n')
    return ''


def is_um2(code, path):
    return code.startswith('2dc8:') or (code == '057e:2009' and
        path == 'pci-0000:1a:00.4-usb-0:2.2')


def batteries(usb, root=Path('/sys/class/power_supply')):
    result = defaultdict(list)
    for supply in sorted(root.glob('*')):
        if read(supply/'type') != 'Battery' or read(supply/'present') == '0':
            continue
        dev = next((p for p in supply.resolve().parents if p in usb), None)
        if dev is None:
            continue
        capacity = read(supply/'capacity')
        level = {'Critical': '极低', 'Low': '低', 'Normal': '中', 'High': '高',
                 'Full': '满电'}.get(read(supply/'capacity_level'), '')
        if capacity.isdecimal() and int(capacity) <= 100:
            level = capacity + '%'
        status = {'Charging': '充电中', 'Full': '已充满',
                  'Discharging': '放电中', 'Not charging': '未充电'}.get(read(supply/'status'), '')
        if level or status:
            result[dev].append(' '.join(filter(None, (level, status))))
    return result


def polling(dev):
    intervals = set()
    for ep in dev.glob(dev.name+':*/ep_*'):
        if read(ep/'type') != 'Interrupt' or read(ep/'direction') != 'in':
            continue
        value = read(ep/'interval')
        if value.endswith(('ms', 'us')) and value[:-2].isdecimal():
            us = int(value[:-2]) * (1000 if value.endswith('ms') else 1)
            if us:
                intervals.add(us)
    return [f'{1000000/us:.6g} Hz' for us in sorted(intervals)]


def vendor_levels(path=Path('/run/seat-panel-battery.json')):
    try:
        with path.open() as f:
            stamp = os.fstat(f.fileno()).st_mtime
            if not 0 <= time.time() - stamp < 900:
                return {}, 0
            return json.load(f), stamp
    except (OSError, ValueError):
        return {}, 0


def paired_headsets(rows, root=Path('/sys/class/bluetooth')):
    adapters = {r['key']: r['seat'] for r in rows if r.get('icon') == 'radio'}
    if not adapters:
        return []
    try:
        raw = query('busctl', '--system', '--json=short', 'call', 'org.bluez', '/',
                    'org.freedesktop.DBus.ObjectManager', 'GetManagedObjects')
        objects = json.loads(raw)['data'][0]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError, TypeError):
        return []
    result = []
    for path, interfaces in objects.items():
        props = {k: v['data'] for k, v in interfaces.get('org.bluez.Device1', {}).items()}
        if not props.get('Paired') or props.get('Icon') not in ('audio-headset', 'audio-headphones'):
            continue
        adapter = Path(props['Adapter']).name
        port = next((p.name for p in (root/adapter).resolve().parents if p.name in adapters), None)
        if not port:
            continue
        original = props.get('Name') or props.get('Alias') or '蓝牙耳机'
        name = 'Bose QC Ultra 头戴式耳机' if original == 'Bose QC Ultra Headphones' else original
        connected = props.get('Connected', False)
        level = interfaces.get('org.bluez.Battery1', {}).get('Percentage', {}).get('data')
        battery = f'{level}%' if connected and isinstance(level, int) and 0 <= level <= 100 else ''
        status = '已连接' if connected else '已配对 · 未连接'
        detail = f'蓝牙  ·  {adapter}  ·  USB {port}'
        more = (f'原始名称  {original}\n{detail}\n电量  {battery or "未上报"}\n'
                '按蓝牙适配器归属显示。实际播放设备请在系统声音设置中查看。')
        result.append(dict(key=f'bt-{hash(path):x}', kind='headset', icon='audio', seat=adapters[port],
                           name=name, original=original, status=status, active=connected,
                           battery=battery, detail=detail, more=more))
    return result


def scan(local_levels=(0, {})):
    usb = [p.resolve() for p in USB.glob('[0-9]*-*') if ':' not in p.name and (p/'idVendor').exists()]
    cards = [p.resolve() for p in DRM.glob('card[0-9]')]
    inputs = [p.resolve() for glob in ('event*', 'js*') for p in INPUT.glob(glob)]
    props = properties(usb + cards + inputs)
    children = defaultdict(list)
    for node in inputs:
        for parent in node.parents:
            if parent in usb:
                children[parent].append(node)
                break
    rows = []
    for card in cards:
        seat = props.get(card, {}).get('ID_SEAT', 'seat0')
        for port in sorted(card.glob('card*-*')):
            if read(port/'status') != 'connected':
                continue
            conn = port.name.split('-', 1)[1]
            enabled = read(port/'enabled') == 'enabled'
            original = monitor_name(port) or conn
            title = MONITOR_NAMES.get(original, original+' 显示器')
            soundbar = conn == 'HDMI-A-2' and original == 'SAMSUNG'
            if soundbar:
                title = '三星 HW-Q990D 回音壁'
            rows.append(dict(key=port.name, kind='hdmi_audio' if soundbar else 'screen', seat=seat,
                name=title, original=original, detail=card.name+'  ·  '+conn,
                status=('HDMI 已启用' if enabled else 'HDMI 未启用') if soundbar else ('使用中' if enabled else '未启用'), active=enabled, icon='audio' if soundbar else 'screen',
                more='原始名称  '+original+'\n'+str(port)+'\nHDMI / DP 接口由显卡管理，不能单独更改 logind 席位。'))
    merge_ioc(rows)
    power = batteries(usb)
    levels, measured = vendor_levels()
    for dev in usb:
        if dev not in props:
            continue
        data = props[dev]
        code = read(dev/'idVendor') + ':' + read(dev/'idProduct')
        parent_seat = data.get('ID_SEAT', 'seat0')
        nodes = sorted(children[dev])
        pads = [p for p in nodes if p.name.startswith('js')]
        seats = {props[p].get('ID_SEAT', 'seat0') for p in (pads or nodes) if p in props}
        seat = next(iter(seats)) if len(seats)==1 else parent_seat
        original = read(dev/'product') or code
        name = original
        um = is_um2(code, data.get('ID_PATH'))
        bt = code in ('20dd:5127', '20bc:5127')
        extra = ''
        if um or bt or pads:
            kind = 'pad'
            if um:
                name = '八位堂  ·  '+{'3109':'接收器','310b':'XInput','2009':'Switch Pro'}.get(code[5:],name)
            if bt:
                name = '北通 KP40A'
            extra = '  ·  ' + pads[0].name if pads else ''
            status = '已识别' if pads else ('待机' if code in ('2dc8:3109','20dd:5127') else '无输入节点')
        elif read(dev/'bDeviceClass') == '09':
            kind, status = 'hub', '已连接'
        elif code == '3837:60c6':
            kind, status = 'usb_audio', '已连接'
        elif nodes and name!='MYSTIC LIGHT':
            kind, status = 'input', '已连接'
        else:
            kind, status = 'usb', '已连接'
        mismatch = bool(seats - {parent_seat})
        if mismatch:
            status = '席位不一致' if um else '分接口分配'
        rates = polling(dev) if kind in ('pad', 'input') else []
        battery = ' / '.join(power[dev])
        source = ''
        devnum = read(dev/'devnum')
        key = f"{dev.name}:{code}:{devnum}"
        stamp, local = local_levels
        use_local = stamp >= measured and time.time() - stamp < 900 and key in local
        values = local if use_local else levels
        if not battery and key in values:
            source = '  ·  接收器 ' + time.strftime('%H:%M', time.localtime(stamp if use_local else measured))
            if values[key] is not None:
                pct, charging = values[key]
                battery = f'{pct}%' + (' 充电中' if charging and pct < 100 else '')
            else:
                source += ' 未返回有效读数'
        summary = ['USB '+dev.name]
        if rates:
            summary.append('标称 '+rates[0])
        if not rates:
            summary.append(code+extra)
        name = display_name(code, name, dev.name)
        info = ['原始名称  '+original, 'USB '+dev.name+'    '+code, '设备编号  '+read(dev/'devnum'),
                '协商速率  '+read(dev/'speed')+' Mb/s', 'USB 归属  '+parent_seat,
                '电源状态  '+read(dev/'power/runtime_status')]
        if name.startswith('珂芝 K75 V2'):
            info.append('型号来源  本机端口标注（KZZI K75 V2）')
        if kind in ('pad', 'input') or battery:
            info.insert(2, '电量  '+(battery or '未上报')+source)
        if rates:
            info.insert(2, 'USB 标称轮询频率  '+' / '.join(rates)+'（非实测回报率）')
        for p in sorted(dev.glob(dev.name+':*')):
            driver = (p/'driver').resolve().name if (p/'driver').exists() else '未绑定'
            info.append(p.name+'    '+driver)
        for p in nodes:
            info.append('/dev/input/'+p.name+'    '+props.get(p,{}).get('ID_SEAT','seat0'))
        types = {k for n in nodes for k,v in props.get(n,{}).items() if v == '1'}
        classes = {read(f) for f in dev.glob(dev.name+':*/bInterfaceClass')}
        icon = kind
        if kind == 'input':
            if 'mouse' in original.lower() or 'basilisk' in original.lower():
                icon = 'mouse'
            elif 'ID_INPUT_KEYBOARD' in types:
                icon = 'keyboard'
            elif 'ID_INPUT_MOUSE' in types:
                icon = 'mouse'
        if kind in ('usb', 'usb_audio') and '01' in classes:
            icon = 'audio'
        if 'e0' in classes:
            icon = 'radio'
        event = next((p for p in nodes if p.name.startswith('event') and
                      props.get(p, {}).get('ID_INPUT_KEYBOARD') != '1' and
                      any(props.get(p, {}).get(k) == '1' for k in ('ID_INPUT_JOYSTICK', 'ID_INPUT_MOUSE'))), None)
        rows.append(dict(event=event.name if event else '', eventPath=event, original=original, key=dev.name, code=code, icon=icon, kind=kind, seat=seat, name=name,
            detail='  ·  '.join(summary), battery=battery, status=status,
            active=not mismatch and (kind!='pad' or bool(pads)), um=um,
            more='\n'.join(info), number=devnum, count=read(dev/'urbnum')))
    rows.extend(paired_headsets(rows))
    rows.sort(key=lambda r: (('pad','screen','hdmi_audio','headset','usb_audio','input','usb','hub').index(r['kind']),r['name']))
    for row in rows:
        if 'code' not in row:
            continue
        members = [r for r in rows if r is row or
                   (row['kind']=='hub' and r['key'].startswith(row['key']+'.'))]
        row['members'] = ','.join(sorted(f"{r['key']}:{r['code']}:{r['number']}" for r in members))
        row['group'] = [r['name'] for r in members if r is not row]
        if any(r.get('um') for r in members):
            row['group'] += [r['name'] for r in rows if r.get('um') and r not in members]
    return dict(rows=rows, sessions=sessions(), owner=int(FLAG.exists()))
