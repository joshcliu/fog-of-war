"""Read-only, preregistered host admission; never changes clocks or host settings."""
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import time


class HostNotReady(RuntimeError):
    pass


def cpu_ticks(text, cpus):
    rows = {}
    for line in text.splitlines():
        parts = line.split()
        if parts and parts[0].startswith('cpu') and parts[0][3:].isdigit():
            cpu = int(parts[0][3:])
            if cpu in cpus:
                values = [int(v) for v in parts[1:9]]
                if len(values) != 8 or min(values) < 0:
                    raise ValueError('Malformed CPU counters')
                # Guest fields are already included in user/nice; exclude them.
                rows[cpu] = (sum(values), values[3])
    if set(rows) != set(cpus):
        raise ValueError('Missing registered CPU counters')
    return rows


def pressure(text, kind):
    row = next(line for line in text.splitlines() if line.split()[0] == kind)
    fields = dict(item.split('=', 1) for item in row.split()[1:])
    value = float(fields['avg10'])
    if not math.isfinite(value) or not 0 <= value <= 100:
        raise ValueError('Invalid pressure percentage')
    return value


def assess(before, after, cpus, logical_cpus, spec):
    idle = {}
    for cpu in cpus:
        total = after['ticks'][cpu][0] - before['ticks'][cpu][0]
        available = after['ticks'][cpu][1] - before['ticks'][cpu][1]
        if total <= 0 or not 0 <= available <= total:
            raise ValueError('CPU counter reset or invalid interval')
        idle[cpu] = available / total
    values = [after['load1'], after['cpuPressure'], after['memoryPressure']]
    if not all(math.isfinite(v) and v >= 0 for v in values):
        raise ValueError('Invalid host measurements')
    checks = dict(
        load=after['load1'] <= logical_cpus * spec['maximumLoadPerLogicalCPU'],
        cpuPressure=after['cpuPressure'] <= spec['maximumCpuPressureAvg10'],
        memoryPressure=after['memoryPressure'] <= spec['maximumMemoryFullAvg10'],
        pinnedIdle=all(v >= spec['minimumPinnedIdleFraction'] for v in idle.values()))
    return dict(eligible=all(checks.values()), checks=checks, idleByCpu=idle,
                load1=after['load1'], cpuPressure=after['cpuPressure'],
                memoryPressure=after['memoryPressure'])


class HostAdmission:
    def __init__(self, spec, cpus, output):
        self.spec, self.cpus = spec, list(cpus)
        self.logical_cpus = os.cpu_count()
        self.waited = 0.
        self.output = Path(output)
        self.output.mkdir(parents=True, exist_ok=False)

    def sample(self):
        return dict(at=datetime.now(timezone.utc).isoformat(),
            ticks=cpu_ticks(Path('/proc/stat').read_text(), self.cpus),
            load1=os.getloadavg()[0],
            cpuPressure=pressure(Path('/proc/pressure/cpu').read_text(), 'some'),
            memoryPressure=pressure(Path('/proc/pressure/memory').read_text(), 'full'))

    def wait(self, label):
        start = time.monotonic()
        limit = min(self.spec['maximumWaitPerGateSeconds'],
                    self.spec['maximumTotalWaitSeconds'] - self.waited)
        prior, consecutive = self.sample(), 0
        with (self.output / (label + '.jsonl')).open('x') as stream:
            try:
                while time.monotonic() - start + self.spec['sampleSeconds'] <= limit:
                    time.sleep(self.spec['sampleSeconds'])
                    current = self.sample()
                    verdict = assess(prior, current, self.cpus, self.logical_cpus, self.spec)
                    consecutive = consecutive + 1 if verdict['eligible'] else 0
                    row = dict(at=current['at'], consecutive=consecutive,
                               elapsedSeconds=time.monotonic() - start,
                               before=prior, after=current, **verdict)
                    stream.write(json.dumps(row) + '\n')
                    stream.flush()
                    print('host-admission', label, json.dumps({k:v for k,v in row.items()
                          if k not in ('before', 'after')}), flush=True)
                    if consecutive >= self.spec['consecutiveSamples']:
                        return row
                    prior = current
                raise HostNotReady('Bounded host-readiness wait expired; no next game launched')
            finally:
                self.waited += time.monotonic() - start
