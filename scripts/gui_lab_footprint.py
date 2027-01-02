"""Only the two disposable desktop child processes, no private text/image sampling."""
import math
import os
import socket
import sys
import time
from pathlib import Path

class UnsupportedPlatform(RuntimeError):
    """Linux procfs process measurements are not portable host measurements."""


def require_linux():
    if sys.platform != 'linux':
        raise UnsupportedPlatform('owned-process footprint requires Linux procfs and sysconf')


def parse_proc_sample(stat, smaps):
    # A Linux comm can contain spaces and ')' characters. Last ')' ends field 2.
    data = stat.rsplit(')', 1)[1].split()
    ticks = int(data[11]) + int(data[12])  # utime + stime; never include children
    rss = [line.split() for line in smaps.splitlines() if line.startswith('Rss:')]
    if len(rss) != 1 or len(rss[0]) != 3 or rss[0][2] != 'kB' or int(rss[0][1]) <= 0:
        raise ValueError('missing process RSS')
    return ticks, int(rss[0][1])


def point(pid):
    require_linux()
    root = Path('/proc') / str(int(pid))
    ticks, rss = parse_proc_sample((root / 'stat').read_text(), (root / 'smaps_rollup').read_text())
    return time.monotonic(), ticks, rss


def reduce_samples(rows, hz):
    if (len(rows) < 2 or hz <= 0 or any(r[1] < 0 or r[2] <= 0 for r in rows) or
            any(b[0] <= a[0] or b[1] < a[1] for a, b in zip(rows, rows[1:]))):
        raise ValueError('invalid process samples')
    elapsed = rows[-1][0] - rows[0][0]
    rss = sorted(r[2] / 1024 for r in rows)
    return {'samples':len(rows), 'window_seconds':round(elapsed, 2),
            'one_core_cpu_mean_percent':round((rows[-1][1] - rows[0][1]) / hz / elapsed * 100, 3),
            'rss_p95_mib':round(rss[math.ceil(.95 * len(rss)) - 1], 2)}


def phase(processes, seconds=20):
    """Call only with the fixture's live Popen children; no machine-wide scan."""
    require_linux()
    if set(processes) != {'a', 'b'} or not 1 <= seconds <= 60:
        raise ValueError('unexpected client set or sampling window')
    rows = {role:[] for role in processes}
    hz = os.sysconf('SC_CLK_TCK')
    begin = time.monotonic()
    for i in range(seconds + 1):
        time.sleep(max(0, begin + i - time.monotonic()))
        for role, child in processes.items():
            if child.poll() is not None:
                raise RuntimeError('owned desktop exited during measurement')
            rows[role].append(point(child.pid))
    return {role:reduce_samples(values, hz) for role, values in rows.items()}


def single_phase(child, seconds=20):
    """Measure one fixture-owned, live Popen desktop; never scan other processes."""
    require_linux()
    if not isinstance(seconds, int) or not 1 <= seconds <= 60:
        raise ValueError('unexpected sampling window')
    rows = []
    hz = os.sysconf('SC_CLK_TCK')
    begin = time.monotonic()
    for i in range(seconds + 1):
        time.sleep(max(0, begin + i - time.monotonic()))
        if child.poll() is not None:
            raise RuntimeError('owned desktop exited during measurement')
        rows.append(point(child.pid))
    return reduce_samples(rows, hz)


def require_free_fixture_port(port):
    """Fail if an active listener owns the fixed private fixture port.

    Linux leaves the prior sequential trial's connections in TIME_WAIT.
    SO_REUSEADDR permits only that normal reuse; SO_REUSEPORT is never enabled.
    The actual owned server still must bind and pass its health check.
    """
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('invalid fixture port')
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as check:
        check.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        check.bind(('127.0.0.1', port))
