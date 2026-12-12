"""Play the first two-move hidden attack from each retrospective hit game against free v7."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import sys
from types import SimpleNamespace

from benchmarks.greek_gift_model.expert_choice_study import audit_frames
from benchmarks.v6_live_forks import family as live
from benchmarks.v7_alias_attack.local_check import ROOT, compute_slot, digest, scorer_env, write
from benchmarks.v7_opening_best_response.attack_lines import FrozenLine, Line, compile_line, RecordedActions
from benchmarks.v7_opening_best_response.study import controller


ID='local-v7-concealed-sequence-forks-2026-11-27-v1'
PLANS=ROOT/'benchmarks/plans'
PLAN=PLANS/(ID+'.json')
CENSUS=ROOT/'results/local-v7-concealed-two-move-sequences-2026-11-27-v1/result.json'
ARMS=('ordinary','recorded','hidden')


def register():
    census=json.loads(CENSUS.read_bytes())
    assert census['summary']['qualifies']
    inputs=json.loads((PLANS/'local-v7-concealed-two-move-sequences-2026-11-27-v1.json').read_bytes())
    parent=json.loads((PLANS/'local-v7-short-attack-best-response-2026-11-27-v1.json').read_bytes())
    cases=[]
    pins=parent['pins']|{str(CENSUS.relative_to(ROOT)):digest(CENSUS),
                         str(Path(__file__).resolve().relative_to(ROOT)):digest(Path(__file__))}
    for g,src in zip(census['games'],inputs['cases'],strict=True):
        assert g['id']==src['id']
        if not g['hits']:
            continue
        hit=min(g['hits'],key=lambda h:h['ply'])
        case=dict(origin=g['id'],source=src['source'],side=int(g['seat']=='black'),ply=hit['ply'],
                  historicalPoints=g['previousPoints'],recorded=hit['ordinary'],
                  hidden=min(hit['alternatives']),replies=hit['defender'])
        pins[case['source']]=digest(ROOT/case['source'])
        cases.append(case)
    assert len(cases)==10
    p={key:parent[key] for key in ('reader','brain','engine','model')}
    write(PLAN,p|dict(id=ID,output='results/'+ID,pins=pins,cases=cases,perOrigin=3,
          start=3427000001,orderSeed=387123,bootstrapSeed=387124,
          hypothesis='A second concealed move can preserve a threat across an opponent decision and beat its recurring defense. The preceding hindsight census reached its four-additional-point gate. Test whether the advantage survives fresh v7 responses and the attacker’s own fog.',
          design='Use the earliest eligible origin in each of the ten hit games, and the lexical first of its verified hidden sequences. Three disjoint future seed streams per origin. Three branches per seed: ordinary v7 from the origin, the recorded pair of attacker moves, and the hidden pair. Compile the two-move prescription into keys derived only from the attacking player’s whole sight and own action history. Use the second move only on a matching private key, otherwise ordinary v7. Defender plays freely from the origin in every branch. Replay the authentic archived prefix, feeding each side only its views and own actions at the archived clocks; independently rebuild the v7 private state with four fixed rounds on the Mac. Match private native choices, root sizes, strategies and completed rounds through the prefix across all three arms. Charge time and increments normally from the origin. Play all games to their referee outcome. Verify every prefix board, action, receipt and clock. Two local lanes, no retries, stop on any forfeit, failed private state or provenance mismatch.',
          gate='Primary unit is the origin, averaging its three matched streams. Require positive mean point gain and strictly positive origin-bootstrap 95% lower bound against each control, with at least three origins containing a hidden-arm early king win and no operational failures. Include unchanged moves, new losses and every selected origin. This is validation on known tactical opportunities and cannot qualify a release.'))


class SeatPlan:
    def __init__(self,seat,prefix,table):
        self.prefix=prefix
        self.policy=FrozenLine(seat,table)

    def choose(self,views,previous,turn,native,menu):
        choice=self.policy.choose(views,previous,turn,native,menu)
        return self.prefix[turn-1] if turn<=len(self.prefix) else choice


def prepare(c,frames):
    first=c['ply']-1
    assert first%2==c['side']
    root=Line.start()
    for f in frames[1:first+1]:
        root=root.play(f['move'])
    options={'ordinary':{}}
    for arm in ('recorded','hidden'):
        line=root
        for candidate,reply in zip(c[arm],c['replies'],strict=True):
            line=line.play(candidate).play(reply)
        defender=1-c['side']
        assert line.views[defender][first+1:first+4]==tuple(f[('white','black')[defender]]
                    for f in frames[first+1:first+4])
        if arm=='hidden':
            assert line.outcome()==(('1-0','0-1')[c['side']],'King capturable')
        # All earlier moves are replayed from the archive in every branch.
        table=compile_line(line,c['side'])
        options[arm]=dict(list(table.items())[-2:])
        assert list(options[arm].values())==list(c[arm])
    return options


def play(p,c,frames,table,arm,seed,folder):
    folder.mkdir()
    g=live.Game()
    first=c['ply']-1
    past=[f['move'] for f in frames[1:first+1]]
    focal=c['side']
    policy=SeatPlan(('white','black')[focal],past[focal::2],table)
    receipts=[]
    with ExitStack() as scope:
        seats=[]
        for idx in (0,1):
            plan=policy if idx==focal else RecordedActions(past[idx::2])
            args=SimpleNamespace(brain=str(ROOT/p['reader' if idx==focal else 'brain']),engine=str(ROOT/p['engine']),
                                 seed=seed+1000000*idx,role='candidate',rounds=4,laboratory=False,planner=plan)
            seat=live.Seat(controller(),args,'wb'[idx])
            scope.callback(seat.close)
            seats.append(seat)
        for i,move in enumerate(past):
            assert g.frames[-1]==frames[i]
            side=g.seat
            row,failure=live.decide(g,seats)
            assert failure is None and row['move']==move
            receipts.append([row.get(k) for k in ('choice','positions','rootWorlds','iterations','strategy')])
            clocks=frames[i+1]['clocks']
            assert clocks[1-side]==g.clocks[1-side] and 2<=clocks[side]<=frames[i]['clocks'][side]+2.001
            g.clocks[side]=clocks[side]-2.
            assert live.commit(g,row) is None
        assert g.frames[-1]==frames[first]
        result=live.play(g,seats)
    live.log_game(folder,'game',g,result)
    assert result and result['failedSide'] is None
    audit_frames(dict(frames=g.frames,**result),800)
    decisions=policy.policy.decisions[len(past[focal::2]):]
    if arm!='ordinary':
        assert decisions and decisions[0][1] in table and decisions[0][3]==c[arm][0]
    points=.5 if result['result']=='1/2-1/2' else float(result['result']==('1-0','0-1')[focal])
    row=dict(seed=seed,arm=arm,points=points,result=result,firstMoves=[r['move'] for r in g.trace[first:first+4]],
             pliesAfterOrigin=len(g.trace)-first,followedSecond=len(decisions)>=2 and decisions[1][1] in table
             and decisions[1][3]==table[decisions[1][1]],early=points==1 and len(g.trace)<=first+4
             and result['reason']=='King capturable',prefixDigest=hashlib.sha256(json.dumps(receipts,sort_keys=True).encode()).hexdigest())
    write(folder/'receipt.json',row)
    return row


def run(p):
    assert all(digest(ROOT/f)==h for f,h in p['pins'].items())
    out=ROOT/p['output']
    out.mkdir(exist_ok=False)
    os.environ.update(scorer_env(ROOT,sys.executable), FOW_PRIOR_MODEL=str(ROOT/p['model']),
                      FOGITOS_TARGET_ACTOR='1', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
    def block(item):
        idx,rep=item
        c=p['cases'][idx]
        with gzip.open(ROOT/c['source'],'rt') as f:
            frames=json.load(f)['frames']
        options=prepare(c,frames)
        seed=p['start']+2048*(p['perOrigin']*idx+rep)
        order=list(ARMS)
        random.Random(p['orderSeed']+seed).shuffle(order)
        rows={arm:play(p,c,frames,options[arm],arm,seed,out/f'{idx}-{rep}-{arm}') for arm in order}
        assert len({r['prefixDigest'] for r in rows.values()})==1, f'prefix mismatch at {idx}/{rep}'
        return dict(origin=idx,rep=rep,rows=rows)
    with ThreadPoolExecutor(max_workers=2) as pool:
        blocks=list(pool.map(block,((i,j) for i in range(len(p['cases'])) for j in range(p['perOrigin']))))
    scores={a:sum(b['rows'][a]['points'] for b in blocks) for a in ARMS}
    n=len(p['cases'])
    gains={}
    for other in ('ordinary','recorded'):
        effects=[sum(b['rows']['hidden']['points']-b['rows'][other]['points'] for b in blocks
                     if b['origin']==i)/p['perOrigin'] for i in range(n)]
        rng=random.Random(p['bootstrapSeed'])
        boot=sorted(sum(rng.choices(effects,k=n))/n for _ in range(5000))
        gains[other]=dict(mean=sum(effects)/n,originPaired95=[boot[124],boot[4874]])
    early={b['origin'] for b in blocks if b['rows']['hidden']['early']}
    write(out/'result.json',dict(games=len(blocks)*3,points=scores,gains=gains,earlyOrigins=sorted(early),
          qualifies=len(early)>=3 and all(v['originPaired95'][0]>0 for v in gains.values()),blocks=blocks))


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with compute_slot(ID):
            run(json.loads(PLAN.read_bytes()))
    else:
        raise SystemExit('use register or no arguments')
