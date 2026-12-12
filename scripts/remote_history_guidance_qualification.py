"""Dispatch one registered learning study through the existing SSH control socket.

Use remote_compute.py for upload/status/fetch. This separate run entry avoids
changing its frozen historical launch profiles or inheriting their8GiB CUDA-
incompatible virtual-address limit. No authentication retries are performed.
"""
import argparse
import json
from pathlib import Path
import shlex
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);args=parser.parse_args()
    path=args.plan.resolve();assert path.is_relative_to(ROOT/'benchmarks/plans')
    plan=json.loads(path.read_text());assert plan['status']=='registered' and plan['resourceProfile']=='learning-rss-v1'
    config=json.loads((ROOT/'.remote-compute.json').read_text())
    if not Path(config['controlSocket']).exists():
        raise SystemExit('Authenticated SSH session unavailable; detached jobs may still be running.')
    ssh=['ssh','-F',config['sshConfig'],'-S',config['controlSocket'],'-o','BatchMode=yes','-o','ProxyCommand=false']
    subprocess.run([*ssh,'-O','check',config['host']],check=True,timeout=10)
    root=Path(config['root'])
    command=['env','UV_CACHE_DIR='+str(root/'.cache/uv'),str(root/plan['python']),str(root/'scripts/learning/history_guidance_qualification_worker.py'),'launch',plan['id'],
             '--plan',str(root/path.relative_to(ROOT))]
    subprocess.run([*ssh,config['host'],shlex.join(command)],check=True,timeout=30)


if __name__=='__main__':main()
