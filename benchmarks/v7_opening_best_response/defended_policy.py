"""Make and assess private move substitutions using timed target replies and sound defenses."""
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
import gzip
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import sys
from zipfile import ZipFile

from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_alias_attack.local_check import ROOT, compute_slot, digest, referee, write
from benchmarks.v7_opening_best_response.certified_queen_prefix import key
from benchmarks.v7_target_structure.private_reply_index import ID as ARCHIVE_ID, PLANS, SIDES
from uniform_random import ObservationTracker
import chess.engine

ID = 'local-v7-defended-private-substitutions-2026-11-27-v1'
PLAN = ROOT/'benchmarks/plans'/(ID+'.json')
ARCHIVE = PLANS/(ARCHIVE_ID+'.json')
OUT = ROOT/'results'/ID
RELEASE = ROOT/'dist/fogitos-v7-tactical32.zip'
CLOCK = ROOT/'benchmarks/plans/local-v7-certified-queen-prefix-2026-11-27-v3.json'


def register():
    archive=json.loads(ARCHIVE.read_bytes())
    clock=json.loads(CLOCK.read_bytes())
    paths=[Path(__file__).resolve(),ARCHIVE,CLOCK,RELEASE,ROOT/clock['engine'],ROOT/clock['brain'],
           ROOT/'vendor/mit-starter/referee.py',ROOT/'vendor/mit-starter/uniform_random.py',
           ROOT/'benchmarks/v7_opening_best_response/certified_queen_prefix.py']
    cases=archive['train']+archive['evaluate']
    assert len({c['seed'] for c in cases})==len(cases)==150
    pins={str(f.relative_to(ROOT)):digest(f) for f in paths}
    for c in cases:
        f=ROOT/c['source']
        assert archive['pins'][c['source']]==digest(f)
        for src in (f,f.parent/'spec.json',*(f.parent/(side+'.jsonl.gz') for side in SIDES)):
            pins[str(src.relative_to(ROOT))]=digest(src)
    write(PLAN,dict(id=ID,train=archive['train'],test=archive['evaluate'],pins=pins,
        turns=8,minGames=6,depth=7,bootstrapSeed=3451800001,
        hypothesis='A move that looks identical to ordinary v7 play to its opponent can score better in the position after a recurring v7 reply while still yielding a sound position under accurate defense.',
        design='Group the first eight own decisions by color, complete private history, and ordinary proposed move. Use 100 distinct natural-start timed v7 versus v7 Linux training games. Enumerate all privately legal alternatives for each key with six distinct games. Require identical next defender sight and legal menu in every training example. Compute the paired gain after replaying the recorded defense, and before that reply allowing best orthodox defense at Stockfish 14 depth 7. Convert cp to 0.95*tanh(cp/400), orthodox mate to +/-0.95, literal fog terminal to +/-1 or 0. Reset hash for each distinct engine position. Full boards are offline labels only. For each key choose the move with largest average observed-reply gain subject to mean gain >=0.05, mean best-defense gain >=0 and observed minus best-defense gain >=0.02. Lexical UCI tiebreak. No coefficient fit. At play time use the first matching private key and native action, once per game, then ordinary v7. Freeze the table and stdin/stdout player before reading assessment positions.',
        gate='Assess the first switch per seat in 50 independent seed groups from a third timed archive previously used for other diagnostics. Report all 100 seats. Give zero observed-reply credit when the defender can distinguish the alternate. Require >=20 switches in total, >=90% of switches indistinguishable, no newly exposed own king, mean best-defense gain >=0, and a positive 95% paired game-bootstrap lower bound on mean observed-reply gain over all seats. Report mean observed minus best-defense gain. The values are offline positional proxies. A passing candidate earns a new full-game timed screen against submitted-source v7. Failure ends this version. Preserve all outcomes.',
        engine=clock['engine'],brain=clock['brain'],model=clock['model']))


@contextmanager
def push(board,move,counts):
    board.push(move)
    state=referee.position_key(board)
    counts[state]+=1
    try:
        yield
    finally:
        counts[state]-=1
        board.pop()


@dataclass
class Case:
    seed: int
    side: str
    lookup: str
    turn: int
    native: str
    reply: str
    legal: frozenset
    board: object
    counts: Counter
    defend_sight: str


def cases(p, part):
    for case in p[part]:
        f=ROOT/case['source']
        spec=json.loads((f.parent/'spec.json').read_bytes())
        with gzip.open(f) as stream:
            game=json.load(stream)
        assert spec['seed']==case['seed'] and not spec['opening']
        assert game['white']==game['black']=='v7' and game['timeControl']=={'baseSeconds':180,'incrementSeconds':2}
        sources={}
        for seat in SIDES:
            with gzip.open(f.parent/(seat+'.jsonl.gz')) as stream:
                sources[seat]=[json.loads(s) for s in stream]
        board=referee.FowBoard()
        counts=Counter([referee.position_key(board)])
        frames=game['frames']
        ids={s:hashlib.sha256(('v7-opening-v1/'+s).encode()).digest() for s in SIDES}
        previous={s:'-' for s in SIDES}
        trackers={s:ObservationTracker(s=='white') for s in SIDES}
        for i,frame in enumerate(frames[:p['turns']*2]):
            if i+2>=len(frames):
                break
            side=SIDES[i%2]
            defender=SIDES[1-i%2]
            for s in SIDES:
                trackers[s].observe(frame[s])
            views=[f[side] for f in frames[max(0,i-1):i+1]]
            ids[side]=key(ids[side],previous[side],views)
            move=frames[i+1]['move']
            receipt=sources[side][i//2]
            assert receipt['move']==move and frame==referee.make_frame(board,frame['clocks'],frame['move'])
            legal=frozenset(m.uci() for m in trackers[side].legal_moves())
            assert move in legal and legal=={m.uci() for m in referee.fow_moves(board)}
            if receipt['decisionSource']=='search':
                yield Case(case['seed'],side,ids[side].hex(),i//2+1,move,frames[i+2]['move'],
                           legal,board.copy(stack=False),counts.copy(),frames[i+1][defender])
            trackers[side].record_move(referee.chess.Move.from_uci(move))
            previous[side]=move
            board.push(board.parse_uci(move))
            counts[referee.position_key(board)]+=1


class Grader:
    def __init__(self,engine,depth):
        self.engine=engine
        self.depth=depth

    @lru_cache(maxsize=100000)
    def white_value(self,fen):
        board=referee.chess.Board(fen)
        score=self.engine.analyse(board,chess.engine.Limit(depth=self.depth),game=object())['score'].white()
        if score.is_mate():
            return .95 if score.score(mate_score=100000)>0 else -.95
        return .95*math.tanh(score.score()/400.)

    def value(self,board,side,outcome):
        if outcome:
            return (1.,0.,-1.)[('1-0','1/2-1/2','0-1').index(outcome[0])]*(1 if side=='white' else -1)
        return self.white_value(board.fen(en_passant='fen'))*(1 if side=='white' else -1)

    def evaluate(self,c,m,reference=None):
        b=c.board
        with push(b,b.parse_uci(m),c.counts):
            terminal=referee.outcome(b,c.counts)
            safe_value=self.value(b,c.side,terminal)
            view=referee.observation(b,b.turn)
            menu=frozenset(r.uci() for r in referee.fow_moves(b))
            if reference is None:
                assert m==c.native and not terminal and view==c.defend_sight and c.reply in menu
            same=not terminal and (reference is None or (view,menu)==reference)
            observed=None
            if same:
                with push(b,b.parse_uci(c.reply),c.counts):
                    observed=self.value(b,c.side,referee.outcome(b,c.counts))
            return (view,menu),safe_value,observed,bool(terminal and safe_value==-1)


def differences(grader,c,move,base):
    _,sound,observed,loss=grader.evaluate(c,move,base[0])
    return dict(sound=sound-base[1],observed=0. if observed is None else observed-base[2],
                matched=observed is not None,immediateLoss=loss)


def fit(grader,examples,p):
    groups=defaultdict(list)
    for c in examples:
        groups[c.side,c.lookup,c.native].append(c)
    table={s:{} for s in SIDES}
    selected=[]
    for (side,k,native),group in groups.items():
        assert len({c.seed for c in group})==len(group)
        if len(group)<p['minGames']:
            continue
        bases=[grader.evaluate(c,native) for c in group]
        options=[]
        for move in sorted(group[0].legal-{native}):
            assert all(c.legal==group[0].legal for c in group)
            rows=[]
            for c,base in zip(group,bases,strict=True):
                d=differences(grader,c,move,base)
                if not d['matched'] or d['immediateLoss']:
                    break
                rows.append(d)
            if len(rows)!=len(group):
                continue
            observed=statistics.mean(r['observed'] for r in rows)
            sound=statistics.mean(r['sound'] for r in rows)
            if observed>=.05 and sound>=0 and observed-sound>=.02:
                options.append((-observed,move,sound))
        if options:
            neg,move,sound=min(options)
            table[side].setdefault(k,{})[native]=move
            selected.append(dict(side=side,key=k,turn=group[0].turn,native=native,move=move,
                                 games=len(group),observed=-neg,sound=sound))
    return table,selected


def make_player(table,turns):
    with ZipFile(RELEASE) as archive:
        source=archive.read('player.py').decode()
    source=replace(source,'    brain=Worker(args,args.role,side)',
                   '    args.policy_seat={"w":"white","b":"black"}[side]\n    brain=Worker(args,args.role,side)')
    init='    try:\n        print(\'ready\',flush=True)'
    source=replace(source,init,"    import hashlib\n    used=False\n"
        "    policy="+repr(table)+"[args.policy_seat]\n"
        "    private_id=hashlib.sha256(('v7-opening-v1/'+args.policy_seat).encode()).digest()\n"+init)
    marker="            actual='-' if prefix"
    source=replace(source,marker,"            if prefix: used=True\n"
        f"            if not used and seq<={turns}:\n"
        "                private_id=hashlib.sha256(private_id+('|'+actual+'|'+'|'.join(views)).encode()).digest()\n"
        "                alternative=policy.get(private_id.hex(),{}).get(choice)\n"
        "                if source=='search' and alternative is not None:\n"
        "                    info['substitutionNative']=choice\n"
        "                    choice=alternative\n"
        "                    used=True\n"+marker)
    compile(source,'player.py','exec')
    return source


def assess(grader,p,table):
    rows={}
    for c in cases(p,'test'):
        pair=(c.seed,c.side)
        alt=table[c.side].get(c.lookup,{}).get(c.native)
        if pair in rows or alt is None:
            continue
        assert alt in c.legal and alt!=c.native
        rows[pair]=dict(seed=c.seed,side=c.side,turn=c.turn,native=c.native,move=alt,
                         **differences(grader,c,alt,grader.evaluate(c,c.native)))
    seeds=[c['seed'] for c in p['test']]
    groups=[sum(rows.get((seed,s),{}).get('observed',0) for s in SIDES)/2 for seed in seeds]
    rng=random.Random(p['bootstrapSeed'])
    boot=sorted(statistics.mean(rng.choices(groups,k=len(groups))) for _ in range(5000))
    n=len(rows)
    correct=sum(r['matched'] for r in rows.values())
    deaths=sum(r['immediateLoss'] for r in rows.values())
    denom=2*len(seeds)
    sound=sum(r['sound'] for r in rows.values())/denom
    observed=statistics.mean(groups)
    return dict(seats=denom,switched=n,aliases=correct,newImmediateLosses=deaths,
                switchByColor=dict(Counter(r['side'] for r in rows.values())),
                observedGain=observed,bestDefenseGain=sound,replyPremium=observed-sound,
                paired95=[boot[124],boot[4874]],qualifies=n>=20 and correct>=.9*n and deaths==0
                and sound>=0 and boot[124]>0,rows=list(rows.values()))


def run():
    p=json.loads(PLAN.read_bytes())
    assert all(digest(ROOT/f)==h for f,h in p['pins'].items())
    OUT.mkdir(exist_ok=False)
    with chess.engine.SimpleEngine.popen_uci([str(ROOT/p['engine'])],timeout=30) as engine:
        engine.configure({'Threads':1,'Hash':16})
        grader=Grader(engine,p['depth'])
        table,summary=fit(grader,cases(p,'train'),p)
        write(OUT/'policy.json',table)
        with (OUT/'player.py').open('x') as f:
            f.write(make_player(table,p['turns']))
        frozen=dict(policy=digest(OUT/'policy.json'),player=digest(OUT/'player.py'),entries=summary)
        write(OUT/'frozen.json',frozen)
        result=assess(grader,p,json.loads((OUT/'policy.json').read_bytes()))
        assert all(digest(OUT/f)==frozen[k] for f,k in [('policy.json','policy'),('player.py','player')])
        write(OUT/'result.json',result)


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with compute_slot(ID):
            run()
    else:
        raise SystemExit('use register or no arguments')
