"""Postgame seat comparison on both matched score-versus-filter blocks against v7."""
import gzip
import json
from collections import Counter,defaultdict
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'vendor/mit-starter'))
import referee
import chess

RESULTS=ROOT/'results'
BLOCKS=[('sketch5-v7-reveal-and-sighting-300-2026-11-24-v1','match'),
        ('sketch5-v7-overnight-field-2026-11-24-v3','replicate')]


def game_stats(d,side):
    side_color=chess.WHITE if side=='white' else chess.BLACK
    rows=list(map(json.loads,gzip.open(d/(side+'.jsonl.gz'))))
    g=json.load(gzip.open(d/'replay.json.gz'))
    b=referee.FowBoard()
    stat=defaultdict(Counter)
    for ply,f in enumerate(g['frames'][1:]):
        move=chess.Move.from_uci(f['move'])
        if b.turn!=side_color:
            b.push(move)
            continue
        if ply//2>=len(rows):
            # Referee can finish before stderr telemetry for the last move flushes.
            assert ply//2==len(rows) and ply>=len(g['frames'])-3
            b.push(move)
            stat['all']['missingTail']+=1
            continue
        t=rows[ply//2]
        assert t['move']==f['move']
        before=b.is_attacked_by(not side_color,b.king(side_color))
        hidden=before and all(g['frames'][ply][side][sq]=='?' for sq in b.attackers(not side_color,b.king(side_color)))
        b.push(move)
        exposed=b.is_attacked_by(not side_color,b.king(side_color))
        attack=b.is_attacked_by(side_color,b.king(not side_color))
        if t['decisionSource']=='prefix':continue
        counts=Counter(turns=1,search=int(t['decisionSource']=='search'),underAttack=int(before),
                       hiddenAttack=int(hidden),createdThreat=int(attack),exposed=int(exposed),
                       fallback=int(t['decisionSource']!='search'),calls=int(t.get('sightCalls',0)>0),
                       directed=int(t.get('sightDirected',0)>0),signals=int(t.get('sightSignals',0)>0),
                       covered=int(t.get('sightPairs',0)>0),directedExpansions=t.get('sightDirected',0),
                       seconds=t.get('sightSeconds',0),iterations=t.get('iterations',0),
                       beliefSeconds=t.get('beliefSeconds',0),earlyCapturable=int(exposed and ply<30),
                       probeSeconds=t.get('replySeconds',0),
                       directedUnderAttack=int(bool(t.get('sightDirected')) and before),
                       directedWhenAttacking=int(bool(t.get('sightDirected')) and attack),
                       exposedWithDirected=int(bool(t.get('sightDirected')) and exposed))
        for name in ('all','early' if ply<24 else 'later'):
            stat[name].update(counts)
    return stat


def delta(values):
    a=np.asarray(values,float)
    rng=np.random.default_rng(387265301)
    boot=a[rng.integers(len(a),size=(25000,len(a)))].mean(axis=1)
    return dict(points=float(a.sum()),mean=float(a.mean()),paired95=np.quantile(boot,[.025,.975]).tolist())


def main():
    by_block={}; pooled=[]; totals=defaultdict(lambda: defaultdict(Counter))
    for name,stage in BLOCKS:
        base=RESULTS/name
        rows=[json.loads(l)['row'] for l in (base/(stage+'-closed.jsonl')).read_text().splitlines()]
        games={(r['seed'],r['color'],r['mode']):r for r in rows if r['opponent']=='v7'}
        seeds=sorted({seed for seed,s,m in games if m=='filter'})
        scores=Counter()
        diff=[]
        for seed in seeds:
            x={}
            for side in ['white','black']:
                for mode in ['filter','score','v7']:
                    r=games.get((seed,side,mode))
                    if r is None:
                        assert mode=='v7' and stage=='match'
                        continue
                    scores[side+' '+mode]+=r['points']
                    x[side+' '+mode]=r['points']
                    paths=[base/stage/r['id']]
                    if stage=='replicate': paths += [RESULTS/name.replace('-v3','-v2')/stage/r['id']]
                    dest=next(d for d in paths if (d/'replay.json.gz').is_file())
                    for k,c in game_stats(dest,side).items():
                        totals[side+' '+mode][k].update(c)
            diff.append([x[side+' score']-x[side+' filter'] for side in ['white','black']])
        pooled.extend(diff)
        by_block[name]=dict(openings=len(seeds),points=scores)
    W,B=zip(*pooled)
    out=dict(blocks=by_block,scoreMinusFilter=dict(white=delta(W),black=delta(B),
             whiteMinusBlack=delta([w-b for w,b in pooled])),perTurn=totals)
    target=RESULTS/'local-v7-sighting-by-color-2026-11-24.json'
    target.write_text(json.dumps(out,indent=2)+'\n')
    print(target)
    print(out['scoreMinusFilter'])
    for key,groups in totals.items():
        for group,c in groups.items():
            if group=='later':continue
            print(key,group,c['turns'],{k:round(100*c[k]/c['turns'],1) for k in ('calls','covered','signals','directed','underAttack','hiddenAttack','createdThreat','exposed','fallback')},round(c['iterations']/c['turns']),round(c['beliefSeconds']/c['turns'],3),round(c['seconds']/c['turns'],3))


if __name__=='__main__':main()
