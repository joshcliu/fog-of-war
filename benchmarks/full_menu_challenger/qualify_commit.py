"""Replay the pending two-ply plan as a player receiving only private messages."""
from dataclasses import asdict
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.full_menu_challenger.contingent_commit import Followup, private_key
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.misty_bridge.adapter import PrivateHistory


def qualify():
    spec = Path(__file__).with_name('contingent-policy-design.json')
    design = read(spec)
    plan = read(ROOT/design['plan'])
    source = ROOT/'results'/design['parent']
    seal = read(source/'sealed.json')
    out = ROOT/'results'/design['id']
    out.mkdir(exist_ok=False)
    save(out/'design.json',design)
    models, maps = {}, {}
    for c in plan['cases'].values():
        side, origin = c['side'], c['index']
        hist = read(ROOT/plan['discovery']/c['id']/(side+'-private.json'))
        key = private_key(side, hist['observations'], hist['ownMoves'])
        assert len(hist['observations'])==c['ply']+1 and str(c['ply']) not in hist['ownMoves']
        for a,action in enumerate(c['actions']):
            votes = []
            for rep in range(2):
                file = source/f'case-{origin:02d}-{a}-{rep}-16.json'
                assert sha(file)==seal[file.name]
                r = read(file)
                votes.append({v['history']:v['answer']['uci'] for v in r['draws']} if r['value'] is not None else {})
            joint = {h:m for h,m in votes[0].items() if votes[1].get(h)==m}
            model = Followup(c['ply'],key,action,joint)
            models[origin,a] = model
            maps[f'{origin}/{a}'] = asdict(model)
    save(out/'policies.json',maps)
    files = [out/'policies.json', source/'sealed.json',spec,Path(__file__),spec.with_name('contingent_commit.py')]
    save(out/'sealed.json',{str(f.relative_to(ROOT)):sha(f) for f in files})
    examples = []
    for j in plan['jobs']:
        origin,arm = j['parent'],j['action']
        c = plan['cases'][str(origin)]
        side = c['side']
        folder = ROOT/plan['output']/f"branch-{j['index']:04d}"
        if read(folder/'result.json')['plies'] <= 2:
            continue
        hist = read(ROOT/plan['discovery']/c['id']/(side+'-private.json'))
        with (folder/side/'private-rpc.jsonl').open() as stream:
            traffic = [json.loads(x) for x in stream]
        # Receive only observations and the focal player's own former actions.
        inputs = [entry['value'] for entry in traffic if entry['direction']=='input']
        restore = next(v for v in inputs if v.get('op')=='restore')
        assert restore['observations']==hist['observations'] and restore['ownMoves']==hist['ownMoves']
        submitted = next(v['move'] for v in inputs if v.get('op')=='force')
        updates = [v['observation'] for v in inputs if v.get('op')=='observe'][:2]
        assert len(updates)==2 and submitted==c['actions'][arm]
        views = hist['observations'] + updates
        actions = dict(hist['ownMoves'])
        actions[str(c['ply'])] = submitted
        tracker = PrivateHistory(side=='white')
        for view in views:
            tracker.accept(view)
        legal = {m.uci() for m in tracker.legal_moves()}
        decision = next(e['value'] for e in traffic if e['direction']=='output' and 'move' in e['value'])
        assert set(decision['legal'])==legal and decision['observation']==views[-1]
        policy = models[origin,arm]
        move = policy.lookup(side,views,actions,legal)
        assert policy.lookup(side,views[:-1],actions,legal) is None
        assert policy.lookup(side,views+[views[-1]],actions,legal) is None
        assert policy.lookup(side,views,{**actions,str(c['ply']):'xxxx'},legal) is None
        changed_view = ['?'*64]+views[1:]
        assert policy.lookup(side,changed_view,actions,legal) is None
        if move:
            assert policy.lookup(side,views,actions,legal-{move}) is None
        with (folder/'moves.jsonl').open() as stream:
            played = [json.loads(next(stream))['move'] for _ in range(3)][2]
        assert played in legal
        examples.append(dict(job=j['index'],origin=origin,side=side,move=move,played=played))
    changed = [x for x in examples if x['move'] is not None and x['move']!=x['played']]
    by_color = {side:len({r['origin'] for r in changed if r['side']==side}) for side in ('white','black')}
    families = sum(by_color.values())
    report = dict(live=len(examples),mapped=sum(x['move'] is not None for x in examples),
                  changed=len(changed),changedFamilies=families,byColor=by_color,
                  passed=families>=8 and min(by_color.values())>=2 and len(changed)>=.2*len(examples),
                  records=examples)
    save(out/'review.json',report)
    print({k:v for k,v in report.items() if k!='records'})


if __name__=='__main__':
    with compute_slot('qualify stored plans against real private histories'):
        qualify()
