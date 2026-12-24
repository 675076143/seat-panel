"""Read-only, on-demand sampling. No elevated access or continuous collector."""
import os
from pathlib import Path
import time

import psutil
from PyQt6.QtCore import QThread, pyqtSignal

GIB = 1024**3
GPU_NAMES = {'0x744c':'Radeon RX 7900 XTX', '0x164e':'Radeon 610M 核显'}


def number(path):
    try:
        return int(path.read_text())
    except (OSError,ValueError):
        return None


def metric(title, value, detail):
    return dict(title=title, value=-1 if value is None else round(value,1), detail=detail)


def gpu_rows(root=Path('/sys/class/drm')):
    rows = []
    for card in sorted(root.glob('card[0-9]*')):
        if not card.name[4:].isdigit():
            continue
        dev = card/'device'
        try:
            title = GPU_NAMES.get((dev/'device').read_text().strip(),card.name)
            if (dev/'power/runtime_status').read_text().strip() == 'suspended':
                rows.append(metric(title,None,'休眠'))
                continue
        except OSError:
            continue
        detail = [dev.resolve().name]
        used,total = number(dev/'mem_info_vram_used'),number(dev/'mem_info_vram_total')
        if total and used is not None:
            detail.append(f'显存 {used/GIB:.2f} / {total/GIB:.2f} GiB')
        for hw in (dev/'hwmon').glob('hwmon*'):
            temp = number(hw/'temp1_input')
            power = number(hw/'power1_average')
            if power is None:
                power = number(hw/'power1_input')
            if temp is not None:
                detail.append(f'{temp/1000:.0f} °C')
            if power is not None:
                detail.append(f'GPU PPT {power/1e6:.0f} W')
        rows.append(metric(title,number(dev/'gpu_busy_percent'),'  ·  '.join(detail)))
    return rows


class Sampler(QThread):
    sampled = pyqtSignal(object)

    def __init__(self,parent):
        super().__init__(parent)
        self.last = {}
        self.last_time = 0

    def run(self):
        try:
            self.sampled.emit(self.collect())
        except (OSError, ValueError, psutil.Error):
            self.sampled.emit([metric('暂时无法采样',None,'正在重试')])

    def collect(self):
        now = time.monotonic()
        dt = now-self.last_time
        before = self.last if 0 < dt < 8 else {}
        self.last_time = now
        current = {}
        cpu = psutil.cpu_times()
        busy = cpu.user+cpu.nice+cpu.system+cpu.irq+cpu.softirq+cpu.steal
        current['cpu'] = busy
        cores = os.cpu_count() or 1
        load = 100*(busy-before['cpu'])/dt/cores if 'cpu' in before else None
        info = [f'{cores} 线程']
        freq = psutil.cpu_freq()
        if freq:
            info.append(f'{freq.current/1000:.2f} GHz')
        for hw in Path('/sys/class/hwmon').glob('hwmon*'):
            try:
                if (hw/'name').read_text().strip()=='k10temp':
                    temp = number(hw/'temp1_input')
                    if temp is not None:
                        info.append(f'Tctl {temp/1000:.1f} °C')
            except OSError:
                continue
        energy = number(Path('/sys/class/powercap/intel-rapl:0/energy_uj'))
        if energy is not None:
            current['power'] = energy
            if 'power' in before and energy>=before['power']:
                info.append(f"封装 {(energy-before['power'])/dt/1e6:.1f} W")
        mem = psutil.virtual_memory()
        rows = [metric('CPU',load,'  ·  '.join(info)),
                metric('内存',mem.percent,f'可用 {mem.available/GIB:.1f} / {mem.total/GIB:.1f} GiB')]
        rows.extend(gpu_rows())
        for uid,user in [(1000,'Robin'),(1001,'Ruby')]:
            base=Path('/sys/fs/cgroup/user.slice')/f'user-{uid}.slice'
            size=number(base/'memory.current')
            if size is None:
                continue
            try:
                counter=int((base/'cpu.stat').read_text().split()[1])
            except (OSError,IndexError,ValueError):
                continue
            current[uid]=counter
            pct=(counter-before[uid])/dt/10000/cores if uid in before and counter>=before[uid] else None
            rows.append(metric(user+' · CPU',pct,f'用户内存 {size/GIB:.1f} GiB'))
        top = []
        for proc in psutil.process_iter(['pid','name','cpu_times','create_time']):
            item = proc.info
            times = item['cpu_times']
            if times is None:
                continue
            key = (item['pid'],item['create_time'])
            current[key] = times.user+times.system
            if key in before:
                pct = (current[key]-before[key])*100/dt/cores
                if pct>0.1:
                    top.append((pct,item['name'] or '进程',item['pid']))
        for pct,name,pid in sorted(top,reverse=True)[:4]:
            rows.append(metric(name,pct,f'CPU 占用  ·  PID {pid}'))
        self.last = current
        return rows
