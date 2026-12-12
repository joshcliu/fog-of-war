"""Independent referee checks, archive transfer and live wrapper checks for the expanded book."""
from collections import Counter, defaultdict
import gzip
import json
import os
import random
import shutil
import sqlite3
import sys
import time
from pathlib import Path

from benchmarks.greek_gift_model import build_expanded_book as build
from benchmarks.greek_gift_model import expanded_book as book
from benchmarks.greek_gift_model import connected_book_study as pilot
from benchmarks.v7_opening_tables.verify import oracle, referee
from benchmarks.greek_gift_model.both_color_book import is_capture_or_promotion

OUT, ROOT, SIDES = build.OUT, build.ROOT, build.SIDES


def always_exposes(boards):
    legal=None
    bad=None
    for fen in boards:
        b=referee.FowBoard(fen)
        moves=referee.fow_moves(b)
        menu={m.uci() for m in moves}
        if legal is None:
            legal=menu
            bad=set(menu)
        assert legal==menu
        for m in moves:
            if m.uci() not in bad: continue
            b.push(m)
            king=b.king(not b.turn)
            if king is not None and not b.is_attacked_by(b.turn,king):
                bad.remove(m.uci())
            b.pop()
    return legal,bad


def replay_hash(side,events):
    history=book.OpeningBook({},side,1)
    for e in events:
        if len(e)==64: key=history.observe([e])
        else: history.commit(e)
    return key


def rules():
    levels=[]
    rng=random.Random(9240801)
    db=sqlite3.connect(OUT/'shallow.sqlite')
    for d in range(6):
        side=SIDES[d%2]
        if d<=3:
            histories=oracle(d)
        else:
            histories=defaultdict(set)
            for _ in range(750):
                b=referee.FowBoard()
                events=[]
                while True:
                    events.append(referee.observation(b,d%2==0))
                    if len(b.move_stack)==d:
                        histories[tuple(events)].add(b.fen(en_passant='fen',promoted=True))
                        break
                    m=rng.choice(sorted(referee.fow_moves(b),key=lambda m:m.uci()))
                    if b.turn==(d%2==0):events.append(m.uci())
                    b.push(m)
                    if referee.outcome(b,Counter()):break
        count=worlds=0
        for events,menu,veto,n in build.records(d):
            if events not in histories:
                assert d>3
                continue
            boards=histories.pop(events)
            actual,loss=always_exposes(boards)
            assert (menu==actual and veto<=loss and n>=len(boards)), (d,events,menu^actual,veto-loss)
            if d<=3: assert veto==loss and n==len(boards)
            key=replay_hash(side,events)
            assert key==book.event_key(side,events)
            row=db.execute('SELECT moves FROM openings WHERE key=?',(bytes.fromhex(key),)).fetchone()
            choices=set(json.loads(row[0]))
            assert choices and choices<=menu and (veto==menu or choices.isdisjoint(veto))
            count+=1
            worlds+=len(boards)
        assert not histories
        levels.append(dict(ply=d,independentHistories=count,independentMemberships=worlds,exhaustive=d<=3))
    db.close()
    build.dump(OUT/'rules.json',levels)


def transfer():
    model=build.read(OUT/'priors.json')
    db=sqlite3.connect(OUT/'shallow.sqlite')
    groups=defaultdict(Counter)
    tiers=defaultdict(Counter)
    reentry=None
    games=0
    for side,g in build.archive({30}):
        active=True
        missed=False
        prefix=[]
        games+=1
        for turn,key,f,m,views in build.decisions(g,side):
            prefix.append((views,m))
            stage=f'{side}-{1+4*((turn-1)//4)}-{4+4*((turn-1)//4)}'
            c=groups[stage]
            c['n']+=1
            original=model['original'].get(key,{})
            active=bool(active and original)
            if turn<=3:
                row=db.execute('SELECT tier,moves FROM openings WHERE key=?',(bytes.fromhex(key),)).fetchone()
                assert row
                tier,weights=row[0],json.loads(row[1])
            else:
                tier,weights=book.advice(model,side,turn,key,f)
            assert set(weights)<=set(f['legal']) and weights
            ranked=sorted(weights,key=lambda u:(-weights[u],u))
            specific=not(tier.endswith('-turn') or tier=='legal')
            offer=turn<=3 or specific
            tiers[stage][tier]+=1
            c['originalCovered']+=active
            c['expandedCovered']+=offer
            c['specific']+=specific
            c['exact']+=tier in ('original','greek-history','field-history')
            c['targetTactical']+=is_capture_or_promotion(f['view'],m)
            if offer:
                c['expandedTop1']+=m==ranked[0]
                c['expandedTop3']+=m in ranked[:3]
            if active and offer:
                oldrank=sorted(original,key=lambda u:(-original[u],u))
                c['common']+=1
                c['oldCommonTop1']+=m==oldrank[0]
                c['newCommonTop1']+=m==ranked[0]
                c['oldCommonTop3']+=m in oldrank[:3]
                c['newCommonTop3']+=m in ranked[:3]
            if missed and offer and turn>3 and reentry is None:
                reentry=(side,g['id'],list(prefix))
            if not offer:missed=True
    db.close()
    assert games==508 and reentry
    # Force the accepted historical path using native-preserve receipts; inspect
    # the recovered eligibility using an actual quiet legal native proposal.
    side,game,trace=reentry
    active_book=book.ExpandedBook(OUT,side,0)
    for views,action in trace[:-1]:
        played,_=active_book.propose(views,action,'incomplete')
        assert played==action
    feature_stream=book.Stream(side)
    for i,(views,action) in enumerate(trace):
        for v in views: f=feature_stream.observe(v,180.)
        if i+1<len(trace): feature_stream.record(action)
    quiet=next(m for m in f['legal'] if not is_capture_or_promotion(f['view'],m))
    _,receipt=active_book.propose(trace[-1][0],quiet,'search')
    active_book.close()
    assert receipt['bookReason']=='book'
    build.dump(OUT/'validation.json',dict(greekVersion=30,games=games,groups=groups,tiers=tiers,
               reentryExample=dict(side=side,game=game,turn=len(trace),tier=receipt['bookTier']),
               measurement='Availability and move imitation on recorded private histories. Tactical veto frequencies require a live v7 choice.'))


def wrapper():
    source=(build.OLD/'book-player.py').read_text()
    start=source.index("    if os.environ.get('FOGITOS_GREEK_CONNECTED_BOOK')")
    end=source.index('    queued=deque();',start)
    replacement="""    if os.environ.get('FOGITOS_EXPANDED_BOOK')=='on':
        from benchmarks.greek_gift_model.expanded_book import ExpandedBook
        book=ExpandedBook(Path(__file__).parent,'white' if side=='w' else 'black',args.seed+511)
"""
    source=source[:start]+replacement+source[end:]
    assert source.count('seq<=8 and not prefix')==1
    source=source.replace('seq<=8 and not prefix','seq<=12 and not prefix')
    compile(source,'expanded-player.py','exec')
    (OUT/'expanded-player.py').write_text(source)


def verify_all():
    rules()
    transfer()
    wrapper()
    shutil.copyfile(build.HERE/'expanded_book_protocol.json',OUT/'protocol.json')
    print('verified rules, validation and historic re-entry',flush=True)


def playing_smoke():
    wrapper()
    play=pilot.play
    os.environ.update(FOW_TACTICAL32='tactical',FOW_STREAMED_SEARCH='0',FOW_PRIOR_MODEL=str(play.base.MODEL),
        FOW_PRIOR_PYTHON=sys.executable,FOW_PRIOR_SCRIPT=str(pilot.INFERENCE/'benchmarks/v6_tactical_sampler/server.py'),
        OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',PYTHONPATH=str(ROOT))
    expected=build.read(pilot.FROZEN/'build.json')
    assert pilot.hash_file(pilot.FROZEN/'pristine')==expected['pristine']
    assert pilot.hash_file(play.base.ENGINE)==expected['stockfish']
    assert all(pilot.hash_file(play.base.MODEL/name)==digest for name,digest in expected['models'].items())
    smoke={}
    for side in SIDES:
        runs={}
        for arm in ('v7','off','on'):
            seed=2791700003
            log=OUT/f'smoke-{side}-{arm}.jsonl'
            if log.exists(): raise FileExistsError(log)
            cmd=pilot.command('v7',seed,log,24)
            if arm!='v7':
                cmd[1]='FOGITOS_EXPANDED_BOOK='+arm
                cmd[3]=str(OUT/'expanded-player.py')
            player=referee.Bot(cmd,side=='white',180,2)
            board=referee.FowBoard()
            history=[]
            pending=[]
            try:
                while len(history)<5:
                    v=referee.observation(board,side=='white')
                    player.observe(v,len(board.move_stack))
                    pending.append(v)
                    if board.turn==(side=='white'):
                        action,_=player.move(180.)
                        history.append((pending,action))
                        pending=[]
                    else:
                        action=min(m.uci() for m in referee.fow_moves(board))
                    assert action in {m.uci() for m in referee.fow_moves(board)}
                    board.push_uci(action)
                    assert referee.outcome(board,Counter()) is None or len(history)==5
                until=time.monotonic()+2
                while time.monotonic()<until and (not log.exists() or len(log.read_text().splitlines())<5):
                    time.sleep(.01)
            finally:
                player.close()
            rows=list(map(json.loads,log.read_text().splitlines()))
            assert len(rows)==5
            runs[arm]=rows
            if arm=='on':
                policy=book.ExpandedBook(OUT,side,seed+511)
                for (views,action),r in zip(history,rows,strict=True):
                    expect,receipt=policy.propose(views,r['bookNative'],r['decisionSource'])
                    assert expect==action and all(r[k]==v for k,v in receipt.items())
                policy.close()
        metrics=('move','strategy','positions','rootWorlds','iterations','expansions')
        assert all(all(a[k]==b[k] for k in metrics) for a,b in zip(runs['off'],runs['v7'],strict=True))
        smoke[side]=[dict(turn=i+1,action=r['move'],native=r['bookNative'],tier=r['bookTier'],reason=r['bookReason']) for i,r in enumerate(runs['on'])]
    build.dump(OUT/'qualification.json',dict(defaultOffParity=5,bothColors=True,on=smoke))
    paths=[Path(__file__),build.HERE/'build_expanded_book.py',build.HERE/'private_book_census.cpp',build.HERE/'expanded_book.py',
           ROOT/'benchmarks/v7_opening_tables/census.cpp',ROOT/'benchmarks/greek_gift_model/opening_book.py',
           ROOT/'benchmarks/public_policy/private_stream.py',ROOT/'vendor/mit-starter/referee.py',ROOT/'vendor/mit-starter/uniform_random.py',
           build.OLD/'book-player.py',build.OLD/'book.json',build.DATA/'manifest.json',
           *[OUT/f for f in ('protocol.json','priors.json','shallow.sqlite','expanded-player.py','training.json','layers.json','rules.json','validation.json','qualification.json')]]
    build.dump(OUT/'provenance.json',dict(files={str(p.relative_to(ROOT)):pilot.hash_file(p) for p in paths},base=expected))
    print('validated both seats of live wrapper',flush=True)
