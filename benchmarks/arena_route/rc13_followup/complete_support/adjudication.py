"""Record immediate referee outcomes for independent grading, including repetition history."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import tarfile

from inventory import referee, save


def collect(dest, paths):
    keys=json.loads(gzip.decompress((dest/'grading-only.json.gz').read_bytes()))
    out={}
    for archive in paths:
        with tarfile.open(archive) as source:
            for item in source:
                p=Path(item.name)
                if not item.isfile() or not p.name.startswith('A3-') or not p.name.endswith('.json.gz'):continue
                op=p.parts[0].split('-')[-1] if len(p.parts)>1 else 'v10'
                slot=op+'-'+p.name.split('.')[0][3:]
                if slot not in keys:continue
                g=json.loads(gzip.decompress(source.extractfile(item).read()))
                k=keys[slot]
                ply=2*(k['turn']-1)+int(slot.endswith('black'))
                board=referee.FowBoard();counts=Counter([referee.position_key(board)])
                for f in g['frames'][1:ply+1]:
                    board.push(board.parse_uci(f['move']))
                    counts[referee.position_key(board)]+=1
                if board.fen(en_passant='fen')!=k['fen'] or slot in out:raise ValueError(slot)
                out[slot]={}
                for move in referee.fow_moves(board):
                    board.push(move)
                    pos=referee.position_key(board);counts[pos]+=1
                    out[slot][move.uci()]=referee.outcome(board,counts)
                    counts[pos]-=1;board.pop()
    if set(out)!=set(keys):raise ValueError('Missing grading cases')
    save(dest/'grading-endings.json.gz',out)


if __name__=='__main__':collect(Path(sys.argv[1]),map(Path,sys.argv[2:]))
