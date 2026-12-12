"""Audit the closed Black decision pairs, including matched private prefixes."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_black_defense.study import summary
from benchmarks.obscuro_transfer.study import audit_frames
import chess
import referee


def read(path):
    if path.suffix=='.gz':
        with gzip.open(path) as f:
            return json.load(f)
    return json.loads(path.read_bytes())


def audit(out):
    p=read(out/'protocol.json')
    ledger=out/'forks-closed.jsonl'
    rows=[]; statuses=Counter(); errs=[]
    by_exposure={}
    for line in ledger.read_bytes().splitlines(keepends=True) if ledger.exists() else []:
        if not line.endswith(b'\n'):
            continue
        rec=json.loads(line)
        if not rec['ok']:
            errs.append(rec)
            continue
        row=rec['row']
        dest=out/'forks'/str(row['index'])
        assert row==read(dest/'receipt.json') and row['seed']==p['origins'][row['index']]['seed']
        if row['enrolled']:
            choice=read(dest/'choice.json')
            pair=read(dest/'pair.json')
            copies=[read(dest/(k+'.json.gz')) for k in ['native','defense']]
            ply=choice['ply']
            a,b=copies
            assert a['frames'][:ply+1]==b['frames'][:ply+1]
            assert a['frames'][ply+1]['clocks']==b['frames'][ply+1]['clocks']
            probe=choice['decision']['defenseProbe']
            assert probe['riskByMove'][row['moves']['native']]>0 and probe['riskByMove'][row['moves']['defense']]==0
            assert probe['alternative']==row['moves']['defense'] and probe['status']=='switch'
            # Referee truth enters only this audit, after both continuations finish.
            position=referee.FowBoard()
            for frame in a['frames'][1:ply+1]:
                position.push(chess.Move.from_uci(frame['move']))
            assert position.turn==chess.BLACK
            exposed={}
            for tag,game in zip(['native','defense'],copies,strict=True):
                assert game['frames'][ply+1]['move']==row['moves'][tag]
                assert game['outcome']==pair['arms'][tag]['outcome']==row['outcomes'][tag]
                audit_frames(dict(frames=game['frames'],**game['outcome']),800)
                position.push(chess.Move.from_uci(row['moves'][tag]))
                exposed[tag]=position.is_attacked_by(chess.WHITE,position.king(chess.BLACK))
                position.pop()
            group=by_exposure.setdefault('original king exposed' if exposed['native'] else 'original king safe',Counter())
            group['pairs']+=1
            group['defense king exposed']+=int(exposed['defense'])
            for tag in ('native','defense'):
                group[tag+' points']+={'0-1':1.,'1/2-1/2':.5,'1-0':0.}[row['outcomes'][tag]['result']]
        else:
            g=read(dest/'unforked.json.gz')
            assert g['outcome']==row['outcome']
            audit_frames(dict(frames=g['frames'],**g['outcome']),800)
        statuses.update(row['probes'])
        rows.append(row)
    assert len({r['index'] for r in rows})==len(rows)
    report=summary(rows,p)
    if (out/'result.json').exists():
        assert report==read(out/'result.json') and len(rows)==len(p['origins']) and not errs
    print(json.dumps(dict(**report,privateProbeCounts=statuses,byImmediateExposure=by_exposure,
                          executionFailures=errs),indent=2))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('results',type=Path)
    audit(ap.parse_args().results)
