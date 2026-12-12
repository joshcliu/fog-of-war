"""Check the same concrete moves with uniform and history-conditioned probabilities."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean
import json
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard,fow_moves,observation,outcome
from benchmarks.compute_slot import compute_slot
from benchmarks.king_posterior.runtime import Instrument
from benchmarks.strategic_options.policy import valid_guard
from benchmarks.strategic_options.register import write_new
from benchmarks.submission_composition.study import read,sha

HERE=Path(__file__).resolve().parent
MODEL=ROOT/'results/sketch5-conditional-king-2026-11-17-v1/model.json'
RATES=ROOT/'results/private-enemy-king-filter-v1/model.json'
SOURCE=ROOT/'results/local-strategic-options-2026-11-17-v1'


def safe_check(board,move):
    hero=board.turn
    board.push(move)
    try:
        return (not board.is_attacked_by(not hero,board.king(hero)) and
                board.is_attacked_by(hero,board.king(not hero)))
    finally:
        board.pop()


def predict(job):
    seat,folder,seed=job
    white=seat=='white'
    # Extract only the private frames; ground truth is introduced separately in grade().
    views=[f[seat] for f in read(folder/'replay.json')['frames']]
    tracker=Instrument(white,read(MODEL),read(RATES)['rates'])
    seen=-1; windows=set(); records=[]
    for row in map(json.loads,(folder/'candidate.jsonl').read_text().splitlines()):
        ply=row['ply'];window=(ply-16)//10
        if ply>95:break
        while seen<ply:
            seen+=1;tracker.observe(views[seen])
        if window<0 or window in windows or not valid_guard(row) or not 8<=len(row['roots'])<=32:
            continue
        if ('k' if white else 'K') in views[ply]:continue
        boards=[FowBoard(f) for f in row['roots']]
        assert all(b.turn==white and observation(b,white)==views[ply] for b in boards)
        boards=[b for b in boards if outcome(b,Counter()) is None]
        if len(boards)<2:continue
        common=set.intersection(*[set(fow_moves(b)) for b in boards])
        moves=[m for m in sorted(common,key=chess.Move.uci) if m.uci() in row['kingGuard']['counts']]
        reweighted=tracker.roots(boards,white)
        weights=reweighted.weights if reweighted is not None else [1.]*len(boards)
        actions=[]
        for move in moves:
            hits=[i for i,b in enumerate(boards) if safe_check(b,move)]
            if 0<len(hits)<len(boards):
                actions.append([move.uci(),len(hits)/len(boards),sum(weights[i] for i in hits)/sum(weights)])
        if actions:
            windows.add(window)
            records.append(dict(ply=ply,actions=actions,kings=sorted({b.king(not white) for b in boards}),
                                roots=len(boards),trackerExhausted=tracker.exhausted))
    return dict(seat=seat,seed=seed,folder=str(folder.relative_to(ROOT)),positions=records)


def grade(g):
    board=FowBoard(); index={r['ply']:r for r in g['positions']}; turns=[]
    for f in read(ROOT/g['folder']/'replay.json')['frames']:
        if f['ply']: board.push_uci(f['move'])
        pos=index.get(f['ply'])
        if not pos:continue
        actions=pos['actions'];hero=board.turn
        assert observation(board,hero)==f[g['seat']]
        labels=[]
        for u,_,_ in actions:
            m=chess.Move.from_uci(u)
            assert m in fow_moves(board)
            labels.append(safe_check(board,m))
        best=[max(range(len(actions)),key=lambda i:actions[i][method]) for method in (1,2)]
        turns.append(dict(ply=f['ply'],actionCount=len(labels),nativeTop=actions[best[0]][0],
                          weightedTop=actions[best[1]][0],absentKing=board.king(not hero) not in pos['kings'],
                          trackerExhausted=pos['trackerExhausted'],labels=list(zip([a[0] for a in actions],labels)),
                          hit=[int(labels[i]) for i in best],
                          brier=[mean((a[j]-t)**2 for a,t in zip(actions,labels)) for j in (1,2)]))
    assert len(turns)==len(index)
    return dict(seed=g['seed'],folder=g['folder'],turns=turns)


def compare(games):
    by=defaultdict(list)
    for g in games:
        rows=g['turns']
        if rows:
            by[g['seed']].append([mean(r[k][j] for r in rows) for k in ('brier','hit') for j in (0,1)])
    scores=[[mean(col) for col in zip(*group)] for group in by.values()]
    values=list(map(mean,zip(*scores)))
    diffs=[r[0]-r[1] for r in scores]
    rng=random.Random(844117851)
    boot=sorted(mean(rng.choices(diffs,k=len(diffs))) for _ in range(10000))
    turns=[r for g in games for r in g['turns']]
    return dict(games=len(games),gamesWithPositions=sum(bool(g['turns']) for g in games),seeds=len(by),
                turns=len(turns),actions=sum(r['actionCount'] for r in turns),absentKings=sum(r['absentKing'] for r in turns),
                trackerExhausted=sum(r['trackerExhausted'] for r in turns),
                changedChoices=sum(r['nativeTop']!=r['weightedTop'] for r in turns),
                bins={f'{lo}-{hi}':sum(lo<=r['ply']<=hi for r in turns) for lo,hi in [(16,35),(36,65),(66,95)]},
                uniformBrier=values[0],weightedBrier=values[1],pairedBrierGain95=[boot[249],boot[9749]],
                uniformTopHit=values[2],weightedTopHit=values[3],
                passed=len(by)>=12 and len(turns)>=100 and boot[249]>0 and values[3]>=values[2])


def main():
    design=read(HERE/'check-forecast.json')
    out=ROOT/'results'/design['id']
    out.mkdir(exist_ok=False)
    write_new(out/'protocol.json',design)
    jobs=[]
    for name,h in read(SOURCE/'sealed.json').items():
        assert sha(SOURCE/name)==h
        g=read(SOURCE/name)
        jobs.append((g['seat'],ROOT/g['game'],g['seed']))
    sources=[HERE/'check-forecast.json',Path(__file__),MODEL,RATES,SOURCE/'sealed.json',
             ROOT/'vendor/mit-starter/referee.py',ROOT/'benchmarks/conditional_king/policy.py',
             ROOT/'benchmarks/king_posterior/runtime.py',ROOT/'benchmarks/private_danger/king_filter.py',
             ROOT/'benchmarks/private_danger/predict.py',*(f/n for _,f,_ in jobs for n in ('replay.json','candidate.jsonl'))]
    pins={str(p.relative_to(ROOT)):sha(p) for p in sources}
    write_new(out/'pins.json',pins)
    with ProcessPoolExecutor(max_workers=6) as pool:
        for i,g in enumerate(pool.map(predict,jobs)):
            write_new(out/f'predictions-{i:03d}.json',g)
    files=sorted(out.glob('predictions-*.json'))
    write_new(out/'sealed.json',{f.name:sha(f) for f in files})
    grades=[grade(read(f)) for f in files]
    write_new(out/'closed-positions.json',grades)
    summary=compare(grades)
    assert all(sha(ROOT/n)==h for n,h in pins.items())
    write_new(out/'review.json',summary)
    print(summary)


if __name__=='__main__':
    with compute_slot('test private king weighting for actual checking moves on a fixed root set'):
        main()
