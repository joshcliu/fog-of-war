"""Paired terminal continuations from previously sealed RC1/leader disagreements."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import referee
from benchmarks.paper_clock import study as shared
from benchmarks.obscuro_retention.study import actor
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v5_deadline_reserve.study import read, write_gz

SIDES = ('white', 'black')
BRANCHES = ('native', 'expert')
FEATURES = ('positions', 'rootWorlds', 'offPathWorlds', 'iterations', 'expansions', 'strategy', 'overflowUpdates')


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def frames(case):
    board = referee.FowBoard()
    history = []
    for i, (move, clocks) in enumerate(zip([None] + case['history'], case['clocks'], strict=True)):
        if i:
            assert board.parse_uci(move) in referee.fow_moves(board)
            board.push_uci(move)
        history.append(referee.make_frame(board, clocks, move))
    assert digest(history) == case['framesDigest']
    assert all(board.parse_uci(case[b]) in referee.fow_moves(board) for b in BRANCHES)
    assert case['native'] != case['expert'] and board.turn == (case['side'] == 'white')
    return history


def signature(row):
    assert row['positions'] > 0
    return {k: row.get(k) for k in FEATURES}


def role_for(case, panel, side):
    return 'candidate' if side == case['side'] or panel == 'rc1' else 'plain'


def validate_prefix(p, c, panel, seed, directory):
    old = frames(c)
    boundary = len(old)-1
    references = {}
    for seat, side in enumerate(SIDES):
        previous = -1
        packets = []
        actions = []
        for n, ply in enumerate(range(seat, boundary+1, 2), 1):
            action = c['native'] if ply == boundary else old[ply+1]['move']
            views = [f[side] for f in old[previous+1:ply+1]]
            packets.append(wire(n, '-', action, 1200., time.monotonic()+1800., views))
            actions.append(action)
            previous = ply
        cmd = [ROOT/p['reserveBrain'], role_for(c,panel,side), side[0], str(seed+seat), ROOT/p['stockfish'], '0']
        proc = subprocess.run(cmd, input=b''.join(packets), capture_output=True, timeout=600)
        (directory/(side+'.stderr')).write_bytes(proc.stderr)
        lines = proc.stdout.splitlines()
        assert lines[0] == b'READY'
        rows = [json.loads(line) for line in lines[1:]]
        assert [r['choice'] for r in rows] == actions[:len(rows)]
        if proc.returncode:
            explained = (b'brain: prefix failed' in proc.stderr or b'Native belief: empty' in proc.stderr)
            if not explained or len(rows)>=len(actions):
                raise RuntimeError(f"unexpected warm-up failure {c['game']} {side}: {proc.stderr[-400:]!r}")
            return dict(eligible=False,side=side,failedTurn=len(rows)+1,completedTurns=len(rows))
        assert len(rows) == len(actions)
        references[side] = [signature(row) for row in rows]
    return dict(eligible=True,prefix=references)


def bot_command(p, role, seed, log, rounds=0):
    return [sys.executable,'-Bu',str(ROOT/p['output']/'prefix_player.py'),'--brain',str(ROOT/p['reserveBrain']),
            '--engine',str(ROOT/p['stockfish']),'--role',role,'--seed',str(seed),'--metrics',str(log),
            '--rounds',str(rounds),'--laboratory']


def qualify(p, out):
    src=(ROOT/'benchmarks/v5_deadline_reserve/player.py').read_text()
    original="""            print('move '+choice,flush=True)
            if metrics:print(json.dumps(row,separators=(',',':')),file=metrics,flush=True)"""
    replacement="""            if prefix and metrics:print(json.dumps(row,separators=(',',':')),file=metrics,flush=True)
            print('move '+choice,flush=True)
            if not prefix and metrics:print(json.dumps(row,separators=(',',':')),file=metrics,flush=True)"""
    assert src.count(original)==1
    (out/'prefix_player.py').write_text(src.replace(original,replacement))
    results = []
    for label in ('frozen', 'plain'):
        log=out/(label+'.jsonl')
        seed=p['safetySeed']
        cmd=(actor(p,'baseline',seed)+['--rounds','4','--metrics',str(log)] if label=='frozen'
             else bot_command(p,'plain',seed,log,4))
        opponent=[sys.executable,str(ROOT/'vendor/mit-starter/baseline.py'),'--seed','483']
        g=referee.run_match(cmd,opponent,max_plies=12)
        assert not g.get('failedSide')
        audit_frames(g,12)
        rows=list(map(json.loads,log.read_text().splitlines()))
        results.append([(r['move'],r['positions'],r['iterations'],r['strategy']) for r in rows])
    common=min(map(len,results))
    assert common>=4 and abs(len(results[0])-len(results[1]))<=1
    assert results[0][:common]==results[1][:common]
    shared.save(out/'parity.json',dict(policy=results[0],supervisor=shared.sha(out/'prefix_player.py')))


def play(p, c, panel, seed, branch, job, canonical):
    old=frames(c)
    boundary=len(old)-1
    actions=[f['move'] for f in old[1:]]+[c[branch]]
    banks=c['clocks']+[c['afterClock']]
    out=ROOT/p['output']
    events=[]
    base=shared.isolated_bot(referee.Bot,events)

    class ReplayPrefix(base):
        def _move(self, remaining):
            seat=int(not self.side)
            ply=getattr(self,'next_ply',seat)
            self.next_ply=ply+2
            if ply>boundary:
                return super()._move(remaining)
            assert abs(remaining-banks[ply][seat])<1e-5
            expected=actions[ply]
            self.send('prefix '+expected)
            actual,_=super()._move(1200.)
            assert actual==expected
            return actual, remaining+2.-banks[ply+1][seat]

    roles=[role_for(c,panel,side) for side in SIDES]
    commands=[bot_command(p,r,seed+i,job/(SIDES[i]+'.jsonl')) for i,r in enumerate(roles)]
    wrapped=shared.limited_bot(ReplayPrefix,out/'slots',6,job/'startup.jsonl')
    shared.save(job/'receipt.json',dict(case=c['game'],roles=roles,branch=branch,seed=seed,commands=commands,
                                      framesDigest=c['framesDigest'],clockAfter=banks[-1]))
    with patch.object(referee,'Bot',wrapped):
        g=referee.run_match(*commands,white_name=roles[0],black_name=roles[1],
                            match_id=c['game']+'-'+panel+'-'+branch,max_plies=10000)
    write_gz(job/'replay.json.gz',g)
    write_gz(job/'isolation.json.gz',events)
    assert g['result']!='*' and 'startup' not in g['reason'].lower()
    audit_frames(g,10000)
    f=g['frames']
    assert len(f)>boundary+1 and f[:boundary+1]==old
    assert f[boundary+1]['move']==c[branch] and f[boundary+1]['clocks']==c['afterClock']
    telemetry={}
    for seat,side in enumerate(SIDES):
        log=job/(side+'.jsonl')
        rows=list(map(json.loads,log.read_text().splitlines()))
        moves=[frame['move'] for frame in f[1+seat::2]]
        n=len(canonical[side])
        assert [r['decisionSource'] for r in rows[:n]]==['prefix']*n
        assert [signature(r) for r in rows[:n]]==canonical[side]
        common=min(len(moves),len(rows))
        assert [r['move'] for r in rows[:common]]==moves[:common]
        assert len(moves)-1<=len(rows)<=len(moves)+int(g.get('failedSide')==side)
        telemetry[side]=dict(sources=dict(Counter(r['decisionSource'] for r in rows[n:])),
            missingFinal=max(0,len(moves)-len(rows)),overflow=max((r.get('overflowUpdates',0) for r in rows),default=0))
        shared.compress(log)
    pts=.5 if g['result']=='1/2-1/2' else float((g['result']=='1-0')==(c['side']=='white'))
    return dict(points=pts,result=g['result'],reason=g['reason'],failed=g.get('failedSide'),telemetry=telemetry,
                afterFork=len(f)-boundary-1,replay=shared.sha(job/'replay.json.gz'))


def summary(rows):
    families=defaultdict(list)
    for row in rows:
        families[row['game']].append(row['expert']['points']-row['native']['points'])
    deltas=[sum(v)/len(v) for v in families.values()]
    rng=random.Random(1936202999)
    means=sorted(sum(rng.choices(deltas,k=len(deltas)))/len(deltas) for _ in range(10000))
    return dict(pairs=len(rows),families=len(families),expert=sum(r['expert']['points'] for r in rows),
        native=sum(r['native']['points'] for r in rows),paired95=[means[249],means[9749]],
        better=sum(r['expert']['points']>r['native']['points'] for r in rows),
        worse=sum(r['expert']['points']<r['native']['points'] for r in rows),
        forfeits=sum(bool(r[b]['failed']) for r in rows for b in BRANCHES))


def main(path):
    p=read(path);out=ROOT/p['output']
    cases={c['game']:c for c in p['cases']}
    if len(sys.argv)>2:
        stage,folder=sys.argv[2:];d=Path(folder);spec=read(d/'spec.json')
        c=cases[spec['game']];panel=spec['panel'];seed=spec['seed']
        if stage=='qualify':
            shared.save(d/'assessment.json',validate_prefix(p,c,panel,seed,d))
        elif stage=='play':
            reference=read(out/'qualify'/spec['id']/'assessment.json')['prefix']
            for b in spec['order']:
                dest=d/b;dest.mkdir()
                score=play(p,c,panel,seed,b,dest,reference)
                shared.save(dest/'score.json',score)
            shared.save(d/'paired.json',dict(**spec,**{b:read(d/b/'score.json') for b in BRANCHES}))
        else:raise ValueError(stage)
        return
    assert len(cases)==27
    for f,h in (p['hashes']|p['remoteHashes']).items():
        assert shared.sha(ROOT/f)==h,f
    out.mkdir(exist_ok=False);shared.save(out/'protocol.json',p)
    qualify(p,out)
    alloc=shared.hardware(p['resources'],32);shared.bounded.LANES=alloc['lanes']
    shared.save(out/'allocation.json',alloc);(out/'slots').mkdir()
    for n in range(6):(out/'slots'/str(n)).touch()
    specs=[]
    for i,c in enumerate(p['cases']):
        for j,panel in enumerate(('v5','rc1')):
            seed=p['seedStart']+4*i+2*j
            order=list(BRANCHES);random.Random(seed).shuffle(order)
            specs.append(dict(id=c['game']+'-'+panel,game=c['game'],panel=panel,side=c['side'],seed=seed,order=order))
    random.Random(p['seedStart']).shuffle(specs)
    def stage(name,items):
        def worker(spec,lane):
            d=out/name/spec['id'];d.mkdir(parents=True)
            shared.save(d/'spec.json',spec)
            done=shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,name,d],d/'worker',lane,
                                           timeout=1600 if name=='qualify' else 3200)
            if done['returncode']:
                raise RuntimeError((d/'worker/stderr.txt').read_text()[-1400:])
            f='assessment.json' if name=='qualify' else 'paired.json'
            result=read(d/f);result.pop('prefix',None)
            return dict(**(spec|result),ok=True)
        def record(r):
            with (out/(name+'.jsonl')).open('a') as f:print(json.dumps(r),file=f)
            print(name,r.get('id'),r.get('eligible',r.get('ok')),r.get('error',''),flush=True)
        rows=shared.schedule(items,alloc['lanes'],worker,record)
        assert len(rows)==len(items) and all(r['ok'] for r in rows)
        return rows
    qualified=stage('qualify',specs)
    good={c for c in cases if all(r['eligible'] for r in qualified if r['game']==c)}
    shared.save(out/'admission.json',dict(eligible=sorted(good),excluded=sorted(cases.keys()-good)))
    if len(good)<20:return
    matched=[s for s in specs if s['game'] in good]
    results=stage('play',matched)
    stats={panel:summary([r for r in results if r['panel']==panel]) for panel in ('v5','rc1')}
    stats['combined']=summary(results)
    stats['designPolicy']=(stats['v5']['expert']-stats['v5']['native']>=.1*len(good)
                           and stats['v5']['paired95'][0]>0 and stats['rc1']['expert']>stats['rc1']['native']
                           and stats['combined']['forfeits']==0)
    shared.save(out/'summary.json',stats)

if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())

