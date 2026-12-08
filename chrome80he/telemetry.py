"""Low-rate Linux host measurements. Missing providers yield unavailable values."""
from dataclasses import dataclass
import subprocess
import time

import psutil


@dataclass(frozen=True)
class Metrics:
    cpu: float | None
    gpu: float | None
    ram: float | None
    rx: float | None
    tx: float | None


def nvidia_usage():
    try:
        result = subprocess.run(
            ["nvidia-smi", "--id=0", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, check=True, timeout=0.8)
        value = float(result.stdout.strip())
        return value if 0 <= value <= 100 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


class Telemetry:
    def __init__(self):
        self.cpu_sample = None
        self.net_sample = None

    def sample(self):
        cpu = ram = rx = tx = None
        try:
            ticks = psutil.cpu_times()
            total = sum(ticks) - ticks.guest - ticks.guest_nice
            idle = ticks.idle + ticks.iowait
            if self.cpu_sample:
                last_total, last_idle = self.cpu_sample
                if total > last_total and idle >= last_idle:
                    cpu = max(0, min(100, 100 * (1 - (idle-last_idle)/(total-last_total))))
            self.cpu_sample = total, idle
        except (OSError, psutil.Error):
            self.cpu_sample = None
        try:
            ram = psutil.virtual_memory().percent
        except (OSError, psutil.Error):
            pass
        try:
            net = psutil.net_io_counters(nowrap=False)
            now = time.monotonic()
            if net is None:
                self.net_sample = None
            else:
                if self.net_sample:
                    then, received, sent = self.net_sample
                    if now > then and net.bytes_recv >= received and net.bytes_sent >= sent:
                        rx = (net.bytes_recv - received) / (now - then)
                        tx = (net.bytes_sent - sent) / (now - then)
                self.net_sample = now, net.bytes_recv, net.bytes_sent
        except (OSError, psutil.Error):
            self.net_sample = None
        return Metrics(cpu, nvidia_usage(), ram, rx, tx)
