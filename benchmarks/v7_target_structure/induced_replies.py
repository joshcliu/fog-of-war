"""Look for a visible setup that draws a different, privately indistinguishable bad reply."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

from benchmarks.v7_target_structure import divergent_setups as twins


ROOT, ref, material = twins.ROOT, twins.referee, twins.material
ID = 'local-v7-induced-reply-opportunities-2026-11-27-v1'
PLAN = twins.PLAN.with_name(ID+'.json')
OUT = twins.OUT.with_name(ID)


def register():
    files = [Path(__file__).resolve(), Path(material.__file__), Path(ref.__file__),
             twins.OUT/'pairs.json', twins.OUT/'result.json', twins.PLAN, twins.twins.OUTPUT]
    twins.write(PLAN,dict(id=ID, inputs={str(p.relative_to(ROOT)):twins.digest(p) for p in files},
        question='Can a visible cue elicit a different v7 reply that our next move could punish?',
        design='Use both directions of every previously observed first divergence with different defender sights and different actual replies in the archived 180+2 twins. Both pre-setup histories and positions are identical. Enumerate every legal setup producing the destination branch’s new defender sight and legal menu. Require both historical replies to remain legal after the alternative setup. Grade that same setup under each reply. Admit only an immediate king win or a net piece capture of at least three material points after the destination reply, with no such payoff after the original reply, and no such payoff on the original played line. Immediate draw, including repetition, ends the line. Capture scoring includes the initial setup and defender reply and charges the strongest opposing capture after our subsequent piece capture. Count a seed once, using at most 1 minus the original attacker points. These are hindsight, conditional gains, and real clocks at matched prefixes can differ. No model or playing policy receives either seat’s hidden data. The measured subject is v7’s choice after receiving different information.',
        selection='Reuse the pre-existing two development archives and the independent third archive for these opening mechanisms. These historical games have been used in earlier work. Save all rows and check every actual sibling and private input, including cases with no gain. Report eligible pairs, cases with both replies cross-legal and distinct affected seeds in both cohorts.',
        gate='Require at least three separate eligible assessment seeds with points left to gain and an optimistic ceiling of at least two extra game points. Passing warrants a private-input intervention that tests the selected plan against independent defender responses. Failing rules out progressing these early archive lines on this evidence. No full-game strength test or extra seeds in this study.'))


def evaluate(row, pins):
    original_frames=ROOT/'results'/row['source']/'direct'/f"direct-v7-{row['seed']}-v7-white"/'replay.json.gz'
    assert twins.digest(original_frames)==pins[str(original_frames.relative_to(ROOT))]
    with gzip.open(original_frames,'rt') as f:
        frames=json.load(f)['frames']
    ply=row['ply']
    board=ref.FowBoard()
    prior=Counter([ref.position_key(board)])
    for frame in frames[1:ply]:
        material.push(board,board.parse_uci(frame['move']),prior)
    actor=board.turn
    shelters=[[],[]]
    for setup in ref.fow_moves(board):
        key=material.push(board,setup,prior)
        if ref.outcome(board,prior) is None:
            view=ref.observation(board,board.turn)
            for i,branch in enumerate(row['branches']):
                if view==branch['view'] and sorted(m.uci() for m in ref.fow_moves(board))==branch['menu']:
                    shelters[i].append(setup.uci())
        material.pop(board,key,prior)
    grades=[]
    for original, destination in ((0,1),(1,0)):
        old,new=(row['branches'][i] for i in (original,destination))
        assert old['view']!=new['view'] and old['reply']!=new['reply']
        assert old['move'] in shelters[original] and new['move'] in shelters[destination]
        def grade(branch, setup, reply):
            scored=material.tactical_value(board,prior,setup,ref.chess.Move.from_uci(reply),
                        branch['view'],{ref.chess.Move.from_uci(m) for m in branch['menu']})
            if scored['terminal'] is None:
                return dict(win=False,material=scored['score'],captures=scored['captures'])
            win=scored['terminal'][0]==('1-0' if actor else '0-1') and scored['terminal'][1]=='King capturable'
            return dict(win=win,material=0,captures=[])
        def profitable(g):
            return g['win'] or g['material']>=3
        hits=[]
        base=grade(old,old['move'],old['reply'])
        available=old['reply'] in new['menu']
        if available and not profitable(base):
            for setup in shelters[destination]:
                after=grade(new,setup,new['reply'])
                if profitable(after) and not profitable(grade(new,setup,old['reply'])):
                    hits.append(dict(setup=setup,**after))
        outcome=row['outcomes'][original]
        points=.5 if outcome=='1/2-1/2' else float(outcome==('1-0' if actor else '0-1'))
        grades.append(dict(originalMove=old['move'],originalReply=old['reply'],inducedReply=new['reply'],
                           originalPoints=points,oldReplyStillLegal=available,candidates=len(shelters[destination]),
                           originalGrade=base,hits=hits))
    return dict(seed=row['seed'],source=row['source'],ply=ply,actor='white' if actor else 'black',directions=grades)


def summarize(rows):
    ceilings=[max((1-d['originalPoints'] for d in r['directions'] if d['hits']),default=0.) for r in rows]
    return dict(pairs=len(rows),testedDirections=sum(d['oldReplyStillLegal'] for r in rows for d in r['directions']),
                candidateSetupsWithOldReply=sum(d['candidates'] for r in rows for d in r['directions'] if d['oldReplyStillLegal']),
                seedsWithTactic=sum(any(d['hits'] for d in r['directions']) for r in rows),
                seedsWithPointsLeft=sum(c>0 for c in ceilings),pointCeiling=sum(ceilings))


def run(plan):
    assert all(twins.digest(ROOT/k)==v for k,v in plan['inputs'].items())
    parents=twins.read(twins.OUT/'pairs.json')
    archive=twins.read(twins.twins.OUTPUT)
    split=twins.read(twins.PLAN)
    OUT.mkdir(exist_ok=False)
    cases=[evaluate(row,archive['pins']) for row in parents if row.get('changedSquares') and not row['sameReply']]
    dev=summarize([r for r in cases if r['source'] in split['train']])
    test=summarize([r for r in cases if r['source']==split['assessment']])
    assert dev['pairs']+test['pairs']==len(cases)
    twins.write(OUT/'graded.json',cases)
    twins.write(OUT/'result.json',dict(plan=twins.digest(PLAN),development=dev,assessment=test,
            qualifies=test['seedsWithPointsLeft']>=3 and test['pointCeiling']>=2.))


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with twins.compute_slot(ID):
            run(twins.read(PLAN))
    else:
        raise SystemExit('use register or no arguments')
