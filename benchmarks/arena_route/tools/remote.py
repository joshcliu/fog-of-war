#!/usr/bin/env python3
"""Run one shell command on Sketch5 through the already-authenticated SSH control socket.

  remote.py 'COMMAND'             # $ROOT is set to the shared checkout on the server
  remote.py --stdin 'COMMAND'     # also pipe this process's stdin to the command (uploads)

Reads host, ssh config and control socket from the main checkout's ignored .remote-compute.json.
Never prompts: BatchMode fails closed when the socket has expired. The arena-route studies live in
/mnt/md0/jcliu/fow-arena-route, outside the shared checkout and its locks.

Do not use `pkill -f PATTERN` inside COMMAND when PATTERN also appears elsewhere in COMMAND: the
remote shell's own command line matches and is killed. Look up process ids and `kill` those.
"""
import json
import shlex
import subprocess
import sys
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[4] / 'fog-of-war' / '.remote-compute.json'


def main():
    cfg = json.loads(CONFIG.read_text())
    # The config file lives in /private/tmp and disappears with a restart; the control socket alone is enough to reuse an
    # authenticated master connection, and ProxyCommand=false still keeps this from ever opening a new one.
    config = cfg['sshConfig'] if Path(cfg['sshConfig']).exists() else '/dev/null'
    ssh = ['ssh', '-F', config, '-S', cfg['controlSocket'], '-o', 'BatchMode=yes', '-o', 'ProxyCommand=false']
    piped = sys.argv[1:2] == ['--stdin']
    command = sys.argv[2] if piped else sys.argv[1]
    result = subprocess.run([*ssh, cfg['host'], 'ROOT=' + shlex.quote(cfg['root']) + '; ' + command],
                            stdin=sys.stdin.buffer if piped else subprocess.DEVNULL, timeout=3600)
    sys.exit(result.returncode)


if __name__ == '__main__':
    main()
