"""Verify the frozen private opening and measure ordinary timed defense."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
from types import SimpleNamespace
from zipfile import ZipFile

from benchmarks.v6_live_forks import family as live
from benchmarks.v6_live_forks.controller import make_controller, replace
from benchmarks.v7_alias_attack.local_check import ROOT, compute_slot, digest, referee, scorer_env, write
from benchmarks.v7_opening_best_response.attack_lines import Line
from benchmarks.v7_opening_best_response.timed_queen_prefix import PARENT, PLAN as OLD_PLAN

ID = 'local-v7-certified-queen-prefix-2026-11-27-v2'
PLAN = OLD_PLAN.with_name(ID+'.json')
ZIP = ROOT/'dist/fogitos-v7-tactical32.zip'
OUT = ROOT/'results'/ID


def key(previous_key, previous_move, views):
    return hashlib.sha256(previous_key+('|'+previous_move+'|'+'|'.join(views)).encode()).digest()


def certify(table):
    root = Line.start()
    first = key(hashlib.sha256(b'v7-opening-v1/white').digest(), '-', root.views[0])
    assert table['black'] == {} and table['white'][first.hex()] == 'c2c3'
    assert 'c2c3' in {m.uci() for m in referee.fow_moves(root.board)}
    after = root.play('c2c3')
    seen = {first.hex()}
    replies = {}
    for reply in referee.fow_moves(after.board):
        child = after.play(reply.uci())
        second = key(first, 'c2c3', child.views[0][-2:]).hex()
        assert table['white'][second] == 'd1a4'
        assert 'd1a4' in {m.uci() for m in referee.fow_moves(child.board)}
        seen.add(second)
        replies[reply.uci()] = second
    assert len(replies) == 20 and seen == set(table['white'])
    return dict(firstKey=first.hex(), secondKeysByBlackMove=replies)


def player_source(table):
    with ZipFile(ZIP) as archive:
        source = archive.read('player.py').decode()
    # The live fork adapter starts at queued=deque(). Initialize the policy
    # after that line so both executables run identical private decisions.
    source = replace(source, "    try:\n        print('ready',flush=True)",
                     "    import hashlib\n"
                     "    opening_state=hashlib.sha256(b'v7-opening-v1/white').digest()\n"
                     "    opening_table="+repr(table['white'])+"\n"
                     "    try:\n        print('ready',flush=True)")
    # Worker commands always retain the native candidate role on both seats.
    # The production entry point knows its seat. The live adapter supplies it
    # as an argument on the very same controller.
    source = replace(source, "    brain=Worker(args,args.role,side)",
                     "    args.opening_side=side\n    brain=Worker(args,args.role,side)")
    marker = "            actual='-' if prefix"
    return replace(source, marker, """            if args.opening_side=='w' and seq<=2 and not prefix:
                opening_state=hashlib.sha256(opening_state+('|'+actual+'|'+'|'.join(views)).encode()).digest()
                opening_key=opening_state.hex()
                info['openingKey']=opening_key
                info['openingNative']=choice
                if opening_key in opening_table:
                    choice=opening_table[opening_key]
                    info['certifiedOpening']=True
"""+marker)


def audit_first_timed():
    old = json.loads(OLD_PLAN.read_bytes())
    hist = Counter()
    for seed in old['seeds']:
        path = ROOT/old['output']/f'{seed}-candidate'/'prefix.json.gz'
        with gzip.open(path) as f:
            game = json.load(f)
        frames, trace = game['frames'], game['trace']
        first = key(hashlib.sha256(b'v7-opening-v1/white').digest(), '-', [frames[0]['white']])
        second = key(first, trace[0]['move'], [f['white'] for f in frames[1:3]])
        table = json.loads((PARENT/'policy.json').read_bytes())['white']
        assert table[second.hex()] == 'd1a4'
        row = trace[2]
        hist[(trace[1]['move'],row['move'],bool(row.get('menuUnsupported')),row['menuLinkedMass'])] += 1
    return [dict(blackFirst=b,whiteSecond=w,menuUnsupported=u,linkedMass=m,count=n)
            for (b,w,u,m),n in sorted(hist.items())]


def register():
    parent = json.loads(OLD_PLAN.read_bytes())
    table = json.loads((PARENT/'policy.json').read_bytes())
    proof = certify(table)
    source = player_source(table)
    compile(source, 'player.py', 'exec')
    pins = {str(f.relative_to(ROOT)):digest(f) for f in (
        Path(__file__).resolve(), ZIP, OLD_PLAN, PARENT/'result.json', PARENT/'policy.json',
        ROOT/parent['brain'], ROOT/parent['engine'], Path(live.__file__).resolve(),
        ROOT/'benchmarks/v6_live_forks/controller.py', ROOT/'vendor/mit-starter/referee.py',
        *(ROOT/parent['model']).glob('*.npz'))}
    plan = {k:parent[k] for k in ('brain','engine','model')}
    write(PLAN, plan|dict(id=ID,output='results/'+ID,pins=pins,proof=proof,
          firstTimedStudy=audit_first_timed(),playerHash=hashlib.sha256(source.encode()).hexdigest(),
          seeds=[3431000001+2048*i for i in range(24)], fixtureSeed=3430800001,
          orderSeed=3433809121, bootstrapSeed=3433907463,
          comparison='24 fresh matched natural starts with unchanged submitted-source Mac v7 Black. White uses the uninstrumented v7 solver in both arms. The experimental release supervisor commits the two certified white private-history actions directly. Original supervisor in control. Two lanes, 180+2, rounds=0. Record clocks, native decisions, exact private keys and actual moves through four plies. No full-game points assigned to surviving positions.',
          integrity='Before enrollment verify both opening actions on every compatible private history and execute the generated stdin/stdout player on White and Black. Require both White interventions on every eligible candidate start, exact shared private key on turn two, unmodified control, legal moves, clean clocks, only native search sources, and no forfeits. Stop on failure and retain all traces. No rerolls.',
          gate=parent['gate']))


def fixture(p, path):
    rows = {}
    for color in ('white','black'):
        line = Line.start()
        for m in ('c2c3','d7d5','d1a4','b8c6'):
            line = line.play(m)
        # Give Black a single genuine decision. White must apply both actions
        # and resume native play with its real move history on the third turn.
        views = line.views[0 if color=='white' else 1]
        wire = ['fow',color[0]+' 180 2']
        for ply in (range(0,5,2) if color=='white' else [1]):
            wire.extend([*views[max(0,ply-1):ply+1], '180'])
        metrics = OUT/(color+'-protocol.jsonl')
        cmd = [sys.executable,'-I','-S','-B','-u',str(path),'--brain',str(ROOT/p['brain']),
               '--engine',str(ROOT/p['engine']),'--seed',str(p['fixtureSeed']),
               '--role','candidate','--rounds','0','--metrics',str(metrics)]
        ret = subprocess.run(cmd,input='\n'.join(wire)+'\n',text=True,capture_output=True,check=True,timeout=150)
        data = [json.loads(s) for s in metrics.read_text().splitlines()]
        assert ret.stdout.splitlines() == ['ready',*['move '+r['move'] for r in data]]
        assert all(r['decisionSource']=='search' for r in data)
        if color=='white':
            assert [r.get('certifiedOpening',False) for r in data] == [True,True,False]
            assert [r['move'] for r in data[:2]] == ['c2c3','d1a4']
            assert data[2]['choice']==data[2]['move'] in {m.uci() for m in referee.fow_moves(line.board)}
        else:
            assert len(data)==1 and 'certifiedOpening' not in data[0] and data[0]['choice']==data[0]['move']
        rows[color]=[r['move'] for r in data]
    write(OUT/'protocol-receipt.json',rows)


def play(p, controller, seed, arm):
    folder = OUT/f'{seed}-{arm}'
    folder.mkdir()
    g = live.Game()
    with ExitStack() as scope:
        seats = []
        for side in (0,1):
            args=SimpleNamespace(brain=str(ROOT/p['brain']),engine=str(ROOT/p['engine']),role='candidate',
                                 seed=seed+1000000*side,rounds=0,laboratory=False,opening_side='wb'[side])
            seat=live.Seat(controller if arm=='candidate' and side==0 else live.CONTROL,args,'wb'[side])
            scope.callback(seat.close)
            seats.append(seat)
        outcome=live.play(g,seats,limit=4)
    live.log_game(folder,'prefix',g,outcome or dict(result='*',reason='four-ply boundary',failedSide=None))
    assert not outcome or outcome['failedSide'] is None
    board=Line.start()
    for i,row in enumerate(g.trace):
        clocks=g.frames[i+1]['clocks']
        prev=g.frames[i]['clocks']
        assert row['decisionSource']=='search' and not board.outcome()
        assert row['move'] in {m.uci() for m in referee.fow_moves(board.board)}
        if arm=='candidate' and i in (0,2):
            assert row['certifiedOpening'] and row['move']==('c2c3' if i==0 else 'd1a4')
            expected=p['proof']['firstKey'] if i==0 else p['proof']['secondKeysByBlackMove'][g.trace[1]['move']]
            assert row['openingKey']==expected
        else:
            assert 'certifiedOpening' not in row and row['move']==row['choice']
        board=board.play(row['move'])
        assert g.frames[i+1]==referee.make_frame(board.board,clocks,row['move'])
        assert 0<clocks[i%2]<=prev[i%2]+2.001 and clocks[1-i%2]==prev[1-i%2]
    assert board.outcome()==((outcome['result'],outcome['reason']) if outcome else None)
    assert len(g.trace)==4
    return dict(moves=board.moves, work=[r.get('iterations') for r in g.trace],outcome=outcome,
                whiteWin=board.outcome()==('1-0','King capturable'))


def run(p):
    assert all(digest(ROOT/f)==h for f,h in p['pins'].items())
    table=json.loads((PARENT/'policy.json').read_bytes())
    assert certify(table)==p['proof']
    source=player_source(table)
    assert hashlib.sha256(source.encode()).hexdigest()==p['playerHash']
    OUT.mkdir(exist_ok=False)
    path=OUT/'player.py'
    with path.open('x') as f:
        f.write(source)
    os.environ.update(scorer_env(ROOT,sys.executable),FOW_PRIOR_MODEL=str(ROOT/p['model']),
                      OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    fixture(p,path)
    controller=make_controller(source)
    def pair(seed):
        order=['native','candidate']
        random.Random(p['orderSeed']+seed).shuffle(order)
        return {a:play(p,controller,seed,a) for a in order}
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows=list(pool.map(pair,p['seeds']))
    wins={a:sum(r[a]['whiteWin'] for r in rows) for a in ('native','candidate')}
    delta=[int(r['candidate']['whiteWin'])-int(r['native']['whiteWin']) for r in rows]
    rng=random.Random(p['bootstrapSeed'])
    interval=sorted(sum(rng.choices(delta,k=len(rows)))/len(rows) for _ in range(5000))
    deep=sum(r[a]['work'][3]>4 for r in rows for a in wins)
    write(OUT/'result.json',dict(earlyWhiteWins=wins,pairs=len(rows),paired95=[interval[124],interval[4874]],
          candidateOpeningsApplied=len(rows),secondBlackIterationsAboveFour=deep,
          qualifies=wins['candidate']>=12 and interval[124]>0 and deep>=.9*2*len(rows),rows=rows))


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with compute_slot(ID):
            run(json.loads(PLAN.read_bytes()))
    else:
        raise SystemExit('use register or no arguments')
