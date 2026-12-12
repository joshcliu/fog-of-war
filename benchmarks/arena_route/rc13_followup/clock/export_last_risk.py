"""Export the last archived private king-risk estimate from each frozen A3 game."""
import gzip
import json
from pathlib import Path
import sys

root=Path('/mnt/md0/jcliu/fow-arena-route/runs')
keys=('decision','bank','move','decisionSource','positions','kingScanned','kingOverride','kingRiskWhole',
      'kingRiskBestWhole','kingRiskLeast','kingRiskSample','kingCheckSeconds','kingCheckFailed')
with gzip.GzipFile(fileobj=sys.stdout.buffer,mode='wb',mtime=0) as dst:
    for op in ('v10','v9','v8'):
        directory=root/('attack-confirm-'+op)/'metrics'
        for path in sorted(directory.glob('A3-*.candidate.jsonl')):
            last=json.loads(path.read_bytes().splitlines()[-1])
            row={k:last.get(k) for k in keys}
            row.update(opponent=op,slot=path.name.split('.')[0])
            dst.write((json.dumps(row,separators=(',',':'))+'\n').encode())
