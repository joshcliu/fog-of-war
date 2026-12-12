"""Emit archived, clock-aligned private search recommendations from the research host."""
import gzip
import json
from pathlib import Path
import sys

FIELDS = ('decision','bank','move','decisionSource','pmax','kingOverride','lastMove','meanMove','meanShare')


def main(root):
    with gzip.GzipFile(fileobj=sys.stdout.buffer,mode='wb',mtime=0) as out:
        for prefix, arm in [('attack-confirm-', 'A3'), ('v11rc7-confirm-', 'v11')]:
            for op in ('v10','v9','v8'):
                study = prefix + op
                for f in sorted((root/study/'metrics').glob(arm+'-*.candidate.jsonl')):
                    rows = [json.loads(l) for l in f.read_text().splitlines()]
                    slot = f.name.split('.')[0]
                    out.write((json.dumps([study,slot,FIELDS,[[r.get(k) for k in FIELDS] for r in rows]],
                                          separators=(',',':'))+'\n').encode())


if __name__=='__main__':
    main(Path(sys.argv[1]))
