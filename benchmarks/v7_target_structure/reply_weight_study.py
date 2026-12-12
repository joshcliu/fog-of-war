"""Test a defender's underweighted tactical replies across distinct archived games."""
from collections import Counter
from contextlib import closing
import gzip
import json
import os
from pathlib import Path
import random
import shutil
from statistics import mean
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.v7_alias_attack.local_check import check_native, private_turns, referee
from benchmarks.v7_target_structure import placement_study, queen_weight_study

lab = queen_weight_study.probe
ID = 'local-v7-reply-danger-transfer-2026-11-27-v1'
PLAN = lab.PLAN.with_name(ID + '.json')
OUT = lab.ROOT / 'results' / ID
HEADER = Path(__file__).with_name('reply_weight.hpp')
ARMS = ('ordinary', 'danger', 'placebo')


def read(path):
    return json.loads(path.read_bytes())


def register():
    placement = read(placement_study.PLAN)
    grades = placement_study.OUT / 'grades.json'
    protocol = read(lab.PLAN)
    pins = dict(protocol['pins'])
    cases = []
    files = [Path(__file__).resolve(), HEADER, lab.PLAN, placement_study.PLAN, grades,
             lab.ROOT / 'benchmarks/v7_alias_attack/local_check.py',
             lab.ROOT / 'benchmarks/v6_tactical_sampler/verify_release.py',
             lab.ROOT / 'vendor/mit-starter/referee.py']
    files.extend((queen_weight_study.OUT / 'native').iterdir())
    for src, row in zip(placement['cases'], read(grades), strict=True):
        assert all(row[k] == value for k, value in src.items())
        if src['group'] != 'transfer' or not row['hits']:
            continue
        game = lab.ROOT / src['folder']
        for name in ('replay.json.gz', 'spec.json'):
            f = game / name
            assert lab.digest(f) == placement['pins'][str(f.relative_to(lab.ROOT))]
            files.append(f)
        first = min(row['hits'], key=lambda hit:hit['ply'])
        cases.append(dict(folder=src['folder'], attacker=src['seat'], ply=first['ply'],
                          alternative=min(first['winning']), historicalReply=first['actualReply'],
                          opening=read(game/'spec.json')['opening'][:4]))
    assert len(cases) == len({tuple(c['opening']) for c in cases}) == 13
    for f in files:
        pins[str(f.relative_to(lab.ROOT))] = lab.digest(f)
    lab.write(PLAN,dict(id=ID, pins=pins, cases=cases, seed=3712100001, bootstrap=3712900001,
        design='Use the earliest eligible same-sight setup in each of 13 hit games from 40 prior transfer families. Two newly seeded private reconstructions per origin, four fixed rounds at each archived bank. Keep all 13 in the denominator. After the native defender picks its own reply, identify its own actual-history root groups in which that reply has a negative terminal child. Choose the group with greatest losing fraction, then greatest unconditional losing chance, then native order. A matched group has zero such risk and positive actual-history chance. Transfer 0.03 group prior from common donors to one recipient. Use 512 further solver updates per arm, fixed leaves, unchanged random stream and exact repeated ordinary arm. The experiment is diagnostic; the historical reply, alternative, attacker sight and referee board are never sent to the worker. Rebuilt search can differ from the arena or archived timed search.',
        primary='On both the actual historical attacking move and its first lexical verified invisible alternative, score whether each sealed reply immediately loses to king capture. Compare excess losses on the hidden branch relative to original: placebo excess minus targeted excess. Average the two replicates within each family, bootstrap families equally. Excluded or nonsearch states contribute zero paired effect. Require positive lower paired 95% bound, at least three net prevented excess losses over 26 reads, interventions in at least five families, and no net increase in immediate losses on the original branch. A pass warrants prospective attacker choices and terminal games; it does not qualify a player. Freeze outcomes before opening the post-search grading. Stop for parity, replay, worker or ledger failures.',
        resources='One native worker at a time under the local compute lock. No changes to binaries in the original results. Local Mac fixed-work diagnostic, with no deployment or external submission.'))


def boards(case, frames):
    ply = case['ply']
    parent = referee.FowBoard()
    prior = Counter([referee.position_key(parent)])
    for f in frames[1:ply]:
        parent.push(parent.parse_uci(f['move']))
        prior[referee.position_key(parent)] += 1
    assert parent.turn == (case['attacker']=='white')
    side = 'black' if parent.turn else 'white'
    assert frames[ply+1]['move'] == case['historicalReply']
    branches = {}
    menus = []
    for name in (frames[ply]['move'], case['alternative']):
        board = parent.copy(stack=False)
        board.push(board.parse_uci(name))
        assert referee.observation(board, board.turn) == frames[ply][side]
        counts = prior.copy()
        counts[referee.position_key(board)] += 1
        assert referee.outcome(board, counts) is None
        legal = {m.uci():m for m in referee.fow_moves(board)}
        losses = set()
        for action, move in legal.items():
            board.push(move)
            if board.is_attacked_by(board.turn,board.king(not board.turn)):
                losses.add(action)
            board.pop()
        branches[name] = losses
        menus.append(set(legal))
    ordinary, hidden = branches.values()
    assert menus[0] == menus[1] and case['historicalReply'] in hidden - ordinary
    return menus[0], ordinary, hidden


def geometry(plan):
    rows = []
    for case in plan['cases']:
        with gzip.open(lab.ROOT/case['folder']/'replay.json.gz','rt') as f:
            frames = json.load(f)['frames']
        menu, original, hidden = boards(case, frames)
        rows.append(dict(folder=case['folder'],ply=case['ply'],legal=len(menu),
                         newlyLosing=sorted(hidden-original),newlySafe=sorted(original-hidden),
                         safeOnBoth=len(menu-original-hidden)))
    lab.write(OUT.with_name(ID+'-menus.json'),dict(plan=lab.digest(PLAN),rows=rows))


def build():
    src = OUT/'source'
    shutil.copytree(queen_weight_study.OUT/'native',src)
    shutil.copyfile(HEADER,src/HEADER.name)
    brain = src/'brain.cpp'
    text = lab.replace(brain.read_text(),'#include "queen_weight.hpp"',
                       '#include "queen_weight.hpp"\n#include "reply_weight.hpp"')
    old = 'if(!prefix && seq==2 && !side) m.fields["weightFork"]=queen_weight::run(*bot->search,bot->history).json();'
    new = '''const char* fork_turn=std::getenv("FOW_REPLY_WEIGHT_TURN");
                if(!prefix && fork_turn && seq==std::stoul(fork_turn))
                    m.fields["replyFork"]=reply_weight::measure(*bot->search,bot->history,result.first).json();'''
    brain.write_text(lab.replace(text,old,new))
    binary = OUT/'reader'
    subprocess.run(['c++','-std=c++17','-O3','-pthread',str(brain),'-o',str(binary)],check=True)
    return binary


def decision(case, frames, binary, engine, seed):
    side = 'black' if case['attacker']=='white' else 'white'
    turns = case['ply']//2+1
    args = SimpleNamespace(brain=str(binary),engine=str(engine),rounds=4,seed=seed)
    with patch.dict(os.environ,{'FOW_REPLY_WEIGHT_TURN':str(turns)}), closing(lab.Worker(args,'candidate',side[0])) as worker:
        for seq,(ply,previous,sights,bank) in enumerate(private_turns(frames,side,turns),1):
            deadline=time.monotonic()+180.
            worker.send(lab.wire(seq,previous,'-',bank,deadline,sights))
            row=worker.read(deadline+5)
            assert row and row['seq']==seq
            if seq<turns:
                assert 'replyFork' not in row
    assert ply==case['ply']
    if 'replyFork' not in row and row['choice']!='-':
        raise ValueError('nonempty decision lacks fork')
    return {k:row[k] for k in ('choice','replyFork','positions','empty','rootWorlds','carriedWorlds','offPathWorlds','freshWorlds','iterations','expansions') if k in row}


def run(plan):
    assert all(lab.digest(lab.ROOT/k)==v for k,v in plan['pins'].items())
    parent=read(lab.PLAN)
    OUT.mkdir(exist_ok=False)
    binary=build()
    engine=lab.ROOT/parent['engine']
    env=lab.scorer_env(lab.ROOT,sys.executable) | {'FOW_PRIOR_MODEL':str(lab.ROOT/parent['model']),
        'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','FOW_REPLY_WEIGHT_TURN':'0'}
    with patch.dict(os.environ,env):
        copies=[(b,engine,dict(os.environ)) for b in (lab.ROOT/parent['brain'],binary)]
        parity={s:check_native(s,copies) for s in ('white','black')}
        lab.write(OUT/'qualification.json',dict(parity=parity,binary=lab.digest(binary),plan=lab.digest(PLAN)))
        effects=[]
        original_cost=0
        active_families=0
        counts=Counter()
        for i,case in enumerate(plan['cases']):
            with gzip.open(lab.ROOT/case['folder']/'replay.json.gz','rt') as f:
                frames=json.load(f)['frames']
            choices=[decision(case,frames,binary,engine,plan['seed']+2048*(i*2+j)) for j in range(2)]
            lab.write(OUT/f'{i:02d}-decisions.json',choices)
            menu,original,hidden=boards(case,frames)
            active=False
            impact=[]
            grades=[]
            for row in choices:
                fork=row.get('replyFork',{'excluded':'no primary search decision'})
                if 'excluded' in fork:
                    counts[fork['excluded']]+=1
                    impact.append(0)
                    grades.append({'excluded':fork['excluded']})
                    continue
                active=True
                counts['included']+=1
                assert fork['repeat']==fork['ordinary'] and fork['danger']['dangerShare']>fork['placebo']['dangerShare']
                assert all(fork[a]['passes']==512 and fork[a]['choice'] in menu and set(fork[a]['strategy'])==menu
                           and abs(sum(fork[a]['strategy'].values())-1)<1e-6 for a in ARMS)
                cost={a:int(fork[a]['choice'] in original) for a in ARMS}
                risk={a:int(fork[a]['choice'] in hidden) for a in ARMS}
                diff=(risk['placebo']-cost['placebo'])-(risk['danger']-cost['danger'])
                original_cost+=cost['danger']-cost['placebo']
                grades.append(dict(original=cost,hidden=risk,excessRemoved=diff))
                impact.append(diff)
            active_families+=int(active)
            effects.append(mean(impact))
            lab.write(OUT/f'{i:02d}-scores.json',grades)
            print(f'{i+1}/{len(plan["cases"])} families complete',flush=True)
    rng=random.Random(plan['bootstrap'])
    boot=sorted(mean(rng.choices(effects,k=len(effects))) for _ in range(10000))
    net=round(2*sum(effects))
    lab.write(OUT/'result.json',dict(plan=lab.digest(PLAN),families=len(effects),activeFamilies=active_families,
        counts=counts,netExcessRemoved=net,originalAdditionalLosses=original_cost,familyEffects=effects,
        meanEffect=mean(effects),paired95=[boot[249],boot[9749]],
        qualifies=active_families>=5 and net>=3 and boot[249]>0 and original_cost<=0))


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif sys.argv[1:]==['menus']:
        geometry(read(PLAN))
    elif not sys.argv[1:]:
        with lab.compute_slot(ID):
            run(read(PLAN))
    else:
        raise SystemExit('use register, menus or no arguments')
