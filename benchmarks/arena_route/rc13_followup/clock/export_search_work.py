"""Read the A3 candidate telemetry on Sketch5 and emit a compact gzip stream."""
import gzip
import json
from pathlib import Path
import sys

FIELDS = ('decision', 'bank', 'positions', 'move', 'iterations', 'loopExpansions',
          'rootWorlds', 'growthStopped', 'topChanges', 'topStableAt', 'loopSeconds', 'heldDiffers')


def main(root):
    with gzip.GzipFile(fileobj=sys.stdout.buffer, mode='wb', mtime=0) as out:
        for opponent in ('v10', 'v9', 'v8'):
            study = 'attack-confirm-' + opponent
            for path in sorted((root / study / 'metrics').glob('A3-*.candidate.jsonl')):
                arm, pair, color = path.name.split('.')[0].split('-')
                rows = [json.loads(line) for line in path.read_text().splitlines()]
                entry = dict(study=study, arm=arm, pair=int(pair), color=color, fields=FIELDS,
                             turns=[[row.get(key) for key in FIELDS] for row in rows])
                out.write((json.dumps(entry, separators=(',', ':')) + '\n').encode())


if __name__ == '__main__':
    main(Path(sys.argv[1]))
