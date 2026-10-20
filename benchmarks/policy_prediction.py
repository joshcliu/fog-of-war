"""Score visible-only opponent predictions on recorded moves, offline only."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
from referee import FowBoard


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directories', type=Path, nargs='+')
    parser.add_argument('--executable', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    rows, commands = [], []
    for directory in args.directories:
        study = json.loads((directory / 'summary.json').read_text())
        for game in study['games']:
            replay = json.loads((directory / game['replay']).read_text())
            board = FowBoard()
            for frame in replay['frames'][1:]:
                if board.turn != (game['color'] == 'white'):
                    commands.append(frame['move'] + ' ' + board.fen(en_passant='fen', promoted=True))
                    rows.append({'directory':str(directory), 'seed':game['seed'], 'candidateColor':game['color'],
                                 'ply':frame['ply']})
                board.push_uci(frame['move'])
    proc = subprocess.run([str(args.executable.resolve()), '--probe', 'opponent-policy'],
                          input='\n'.join(commands)+'\n', text=True, capture_output=True, check=True)
    predictions = [json.loads(line) for line in proc.stdout.splitlines()]
    assert len(predictions) == len(rows)
    for row,prediction in zip(rows,predictions):row.update(prediction)
    summary = {'moves':len(rows)}
    for mode in ('modeled','uniform'):
        summary[mode+'LogLoss'] = sum(-math.log(r[mode+'Probability']) for r in rows)/len(rows)
        summary[mode+'Brier'] = sum(r[mode+'Brier'] for r in rows)/len(rows)
    result = {'summary':summary,'rows':rows,'commands':commands,
              'binarySha256':hashlib.sha256(args.executable.read_bytes()).hexdigest(),
              'qualification':'Offline labels only. Policies see hypothesized private observations, never hidden pieces.'}
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(summary,indent=2))


if __name__ == '__main__':main()
