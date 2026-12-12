"""Search every concealed Black move through move three against timed v7 transcripts."""
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path
import sys

from benchmarks.v7_alias_attack.local_check import ROOT, compute_slot, digest, referee, write
from benchmarks.v7_opening_best_response.attack_lines import FrozenLine
from uniform_random import ObservationTracker


ID='local-v7-black-exact-concealed-opening-2026-11-27-v1'
PLANS=ROOT/'benchmarks/plans'
PLAN=PLANS/(ID+'.json')
DEPTH=3


def register():
    parent=PLANS/'local-v7-transferred-private-replies-2026-11-27-v1.json'
    data=json.loads(parent.read_bytes())
    pins={c['source']:data['pins'][c['source']] for c in data['train']+data['evaluate']}
    paths=[parent,Path(__file__).resolve(), ROOT/'benchmarks/v7_opening_best_response/attack_lines.py',
           ROOT/'vendor/mit-starter/referee.py',ROOT/'vendor/mit-starter/uniform_random.py',
           ROOT/'results/local-v7-short-attack-best-response-2026-11-27-v1/black-options.json']
    assert json.loads(paths[-1].read_bytes())==[]
    pins.update({str(f.relative_to(ROOT)):digest(f) for f in paths})
    write(PLAN,dict(id=ID,output='results/'+ID,train=data['train'],test=data['evaluate'],pins=pins,
        design='Use 100 distinct seeds from two timed v7 natural-start training archives. For every possible Black action up to its third turn, continue through the recorded White reply only when the complete White observation stream, own actions and legal menu still agree. Check terminal and repetition rules along each alternative history. Save paths that leave the White king capturable. Use dynamic programming to find one Black private-history table maximizing the number of training games with a certified early win under those constraints. All legal Black moves are considered. No beam cutoff, engine approximation, queen-specific rule or outcome labels for unresolved positions. Tie-break lexicographically. Replay the frozen table to verify the training optimum and evaluate it once on 50 unseen seeds from a third cohort. These cohorts were previously used for other reply prediction diagnostics.',
        gate='Require at least ten additional certified early Black wins on the 50 held-out games versus the number of early Black wins in the unaltered archive, across at least three different complete White decision histories. Report every unknown branch and every represented initial White opening. The move table sees only Black observations and its own previous moves. Real Black clocks, White search budgets and nondeterministic White replies may differ in a counterfactual, so this is an offline feasibility result. Only a passing table earns fresh full games against freely acting v7.',
        resources='Single local CPU under compute lock. Separate output, no fitting on assessment examples or seed retries.'))


def pattern(case):
    with gzip.open(ROOT/case['source'],'rt') as stream:
        game=json.load(stream)
    assert game['white']==game['black']=='v7'
    frames=game['frames'][:2*DEPTH+2]
    tracker=ObservationTracker(True)
    menus=[]
    for i,f in enumerate(frames):
        tracker.observe(f['white'])
        if i%2==0 and i+1<len(frames):
            moves=tuple(sorted(m.uci() for m in tracker.legal_moves()))
            actual=frames[i+1]['move']
            assert actual in moves
            menus.append(moves)
            tracker.record_move(referee.chess.Move.from_uci(actual))
    white=tuple(f['move'] for f in frames[1::2])
    views=tuple(f['white'] for f in frames)
    return (white,views,tuple(menus)), (game['result']=='0-1' and len(game['frames'])<=2*DEPTH+2)


def travel(sample,table=None):
    white,views,menus=sample
    board=referee.FowBoard()
    counts=Counter([referee.position_key(board)])
    def push(m):
        board.push(m)
        key=referee.position_key(board)
        counts[key]+=1
        return key
    def pop(key):
        counts[key]-=1
        board.pop()
    wins=[]
    work=Counter()
    def search(d,prior,last,path,before):
        if d>=len(white)-1:
            work['archiveEnded']+=1
            return
        assert not board.turn
        packet=(before,referee.observation(board,False))
        state=hashlib.sha256(prior+('|'+last+'|'+'|'.join(packet)).encode()).digest()
        key=state.hex()
        choices=referee.fow_moves(board)
        if table is not None:
            if key not in table:
                work['noPrivateEntry']+=1
                return
            choices=[board.parse_uci(table[key])]
        for action in choices:
            work['attempts']+=1
            k=push(action)
            if referee.outcome(board,counts) is not None:
                work['endsAfterBlack']+=1
            elif referee.observation(board,True)!=views[2*d+2]:
                work['differentWhiteView']+=1
            else:
                legal=tuple(sorted(m.uci() for m in referee.fow_moves(board)))
                if legal!=menus[d+1]:
                    work['differentWhiteMenu']+=1
                    pop(k)
                    continue
                black_view=referee.observation(board,False)
                k2=push(board.parse_uci(white[d+1]))
                steps=path+((key,action.uci()),)
                outcome=referee.outcome(board,counts)
                if outcome==('0-1','King capturable'):
                    wins.append(steps)
                elif outcome is None and d+1<DEPTH and referee.observation(board,True)==views[2*d+3]:
                    search(d+1,state,action.uci(),steps,black_view)
                pop(k2)
            pop(k)
    first_view=referee.observation(board,False)
    push(board.parse_uci(white[0]))
    assert referee.observation(board,True)==views[1]
    search(0,FrozenLine('black',{}).state,'-',(),first_view)
    assert len(set(wins))==len(wins) and (table is None or len(wins)<=1)
    return wins,work


def optimal(examples):
    endings=Counter()
    continuations=defaultdict(lambda:defaultdict(set))
    parents={}
    initial=set()
    for win_list in examples:
        for path in win_list:
            initial.add(path[0][0])
            for index,(key,action) in enumerate(path):
                children=continuations[key][action]
                if index+1==len(path):
                    endings[key,action]+=1
                else:
                    child=path[index+1][0]
                    assert parents.setdefault(child,(key,action))==(key,action)
                    children.add(child)
    decisions={}
    @lru_cache(maxsize=None)
    def solve(key):
        totals={m:endings[key,m]+sum(solve(child) for child in children)
                for m,children in continuations[key].items()}
        choice=min(totals,key=lambda a:(-totals[a],a))
        decisions[key]=choice
        return totals[choice]
    score=sum(solve(key) for key in initial)
    def emit(key,table):
        action=decisions[key]
        table[key]=action
        for child in continuations[key][action]:
            emit(child,table)
    table={}
    for key in initial:
        emit(key,table)
    return score,table


def run(p):
    assert all(digest(ROOT/f)==h for f,h in p['pins'].items())
    out=ROOT/p['output']
    out.mkdir(exist_ok=False)
    training=[pattern(case)[0] for case in p['train']]
    cached={}
    work=Counter()
    for sample in dict.fromkeys(training):
        cached[sample],cost=travel(sample)
        work.update(cost)
    wins,table=optimal([cached[s] for s in training])
    write(out/'policy.json',{'white':{},'black':table})
    checksum=digest(out/'policy.json')
    frozen=json.loads((out/'policy.json').read_bytes())['black']
    assert sum(bool(travel(s,frozen)[0]) for s in training)==wins
    write(out/'frozen.json',dict(sha256=checksum,keys=len(table),wins=wins,
          trainingCases=len(training),distinctWhiteRecords=len(cached),
          hindsightGames=sum(bool(cached[s]) for s in training),searchWork=work))
    held=[]
    histories=set()
    for case in p['test']:
        sample,original=pattern(case)
        plans,work=travel(sample,frozen)
        if plans:
            d=len(plans[0])
            histories.add((sample[0][:d+1],sample[1][:2*d+1]))
        held.append(dict(seed=case['seed'],whiteFirst=sample[0][0],originalEarlyWin=original,
                         possibleEarlyWin=bool(plans),plan=plans,work=work))
    found=sum(r['possibleEarlyWin'] for r in held)
    original=sum(r['originalEarlyWin'] for r in held)
    assert checksum==digest(out/'policy.json')
    write(out/'result.json',dict(trainingWins=wins,individuallyReachableTrainingWins=sum(bool(cached[s]) for s in training),
          testCount=len(held),certifiedEarlyWins=found,originalEarlyWins=original,distinctWinningHistories=len(histories),
          privateKeys=len(table),qualifies=found-original>=10 and len(histories)>=3,held=held,sha256=checksum))


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with compute_slot(ID):
            run(json.loads(PLAN.read_bytes()))
    else:
        raise SystemExit('use register or no arguments')
