"""Compare frozen leaf values on incoming attacks with their played continuations."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "vendor/mit-starter"))
import referee


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def collect(inputs, probe, engine):
    frozen = json.loads((HERE / "protocol.json").read_text())["sources"]
    if {p.name: sha(p) for p in inputs} != frozen:
        raise ValueError("Archive hash mismatch")
    games = {}
    wire = []
    for path in inputs:
        with tarfile.open(path) as tar:
            for member in tar:
                if not member.isfile() or not member.name.endswith(".json.gz"):
                    continue
                entry = Path(member.name)
                arm, pair, seat = entry.name.split(".")[0].split("-")
                opponent = entry.parts[0].split("-")[-1] if len(entry.parts) > 1 else "v10"
                key = f"{arm}-{opponent}/{pair}/{seat}"
                g = json.loads(gzip.decompress(tar.extractfile(member).read()))
                if key in games or g[seat] != arm or g["timeControl"] != {"baseSeconds":180, "incrementSeconds":2}:
                    raise ValueError(key)
                g["points"] = 0.5 if g["result"] == "1/2-1/2" else float(g["result"] == ("1-0" if seat=="white" else "0-1"))
                if g['result'] not in ('1-0','0-1','1/2-1/2'):
                    raise ValueError((key, g['result']))
                games[key] = g
                wire.append(f"GAME {key} {int(seat == 'white')}")
                for before, after in zip(g["frames"], g["frames"][1:]):
                    wire.append(f"{after['move']} {before['white']} {before['black']} {int(after['ply']<len(g['frames'])-1)}")
    proc = subprocess.run([probe, engine], input="\n".join(wire)+"\n", text=True, stdout=subprocess.PIPE, check=True)
    scored = {}
    for line in proc.stdout.splitlines():
        key, ply, seen, signed = line.split()
        index = key, int(ply)
        if index in scored: raise ValueError(index)
        scored[index] = bool(int(seen)), float(signed)
    rows = []
    for key, g in games.items():
        panel, pair, seat = key.split("/")
        side = seat=="white"
        board = referee.FowBoard()
        for f in g['frames'][1:]:
            board.push_uci(f['move'])
            ply = f['ply']
            if board.turn != side or ply >= len(g['frames'])-1: continue
            attackers = board.attackers(not side, board.king(side))
            if not attackers: continue
            seen = any(f[seat][sq] != '?' for sq in attackers)
            native_seen, signed = scored.pop((key, ply))
            if native_seen != seen or not -1 <= signed <= 1: raise ValueError((key, ply))
            stock = (1+signed)/2
            priced = (1+max(-.999, signed-.3*(1+signed)))/2
            next_frame = g['frames'][ply+1]
            immediate = ply+1==len(g['frames'])-1 and g['reason']=='King capturable' and g['points']==0
            rows.append(dict(panel=panel,pair=int(pair),seat=seat,ply=ply,seen=seen,stock=stock,priced=priced,
                points=g['points'],immediate=immediate,bank=f['clocks'][int(not side)],reply=next_frame['move'],attack=f['move']))
    if scored or len(games)!=800: raise ValueError(('inventory',len(games),len(scored)))
    return rows, games


def summarize(rows, all_games):
    panels = {}
    for panel in sorted({k.split('/')[0] for k in all_games}):
        ids = {int(k.split('/')[1]) for k in all_games if k.startswith(panel+'/')}
        if ids != set(range(100 if panel.endswith('v10') else 50)): raise ValueError(panel)
        reports = {}
        for seen in (False, True):
            group = [r for r in rows if r['panel']==panel and r['seen']==seen]
            by_game = defaultdict(list)
            for r in group: by_game[r['pair'],r['seat']].append(r)
            units = np.zeros((len(ids), 6))
            for (pair, _), gr in by_game.items():
                y = gr[0]['points']
                raw, priced = [np.array([r[k] for r in gr]) for k in ('stock','priced')]
                units[pair] += [1, np.mean((raw-y)**2), np.mean((priced-y)**2), np.mean(raw), np.mean(priced), y]
            total = units.sum(axis=0)
            rng = np.random.default_rng(613902)
            samples = units[rng.integers(len(ids),size=(10000,len(ids)))].sum(axis=1)
            samples = samples[samples[:,0]>0]
            delta = (samples[:,1]-samples[:,2])/samples[:,0]
            n, base, test, raw, priced, target = total
            reports['visible' if seen else 'hidden'] = dict(games=int(n),positions=len(group),
                immediateLosses=sum(r['immediate'] for r in group),rawBrier=base/n,pricedBrier=test/n,
                improvement=(base-test)/n,paired95=np.quantile(delta,[.025,.975]).tolist(),
                rawPrediction=raw/n,pricedPrediction=priced/n,actualEventualPoints=target/n)
        panels[panel] = reports
    if len(panels)!=6: raise ValueError('Missing field')
    passed = all(panels[p]['hidden']['games']>=30 for p in ('A3-v10','rc12-v10'))
    passed &= panels['A3-v10']['hidden']['paired95'][0]>0
    passed &= all(panels[p]['hidden']['improvement']>0 for p in ('rc12-v10','rc12-v9','rc12-v8'))
    return panels, bool(passed)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('probe',type=Path); parser.add_argument('engine',type=Path)
    parser.add_argument('out',type=Path); parser.add_argument('archive',nargs=3,type=Path)
    args=parser.parse_args()
    rows,games=collect(args.archive,args.probe,args.engine)
    panels,passed=summarize(rows,games)
    result=dict(passed=passed,panels=panels,archives={p.name:sha(p) for p in args.archive},
        artifacts={p.name:sha(p) for p in [args.probe,args.engine,HERE/'probe.cpp',HERE/'protocol.json',Path(__file__)]})
    with (args.out/'positions.jsonl.gz').open('xb') as out:
        out.write(gzip.compress(('\n'.join(json.dumps(r,separators=(',',':')) for r in rows)+'\n').encode(),mtime=0))
    with (args.out/'decision.json').open('x') as out: json.dump(result,out,indent=2)
    print(json.dumps(result,indent=2))
