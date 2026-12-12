"""Independent complete24-game audit, including search-root ancestry.

No bot execution and no feature tuning. Referee truth is confined to legal-game
reconstruction; ancestry verification uses only the player's previous search and
private observation history.
"""
import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_capacity_early.terminal_review import Reader, replay_truth
from benchmarks.misty_lazy_material.local_screen import schedule, summarize
from benchmarks.misty_tree_capacity.safety import audit
from benchmarks.misty_root_reuse.wire import lineage


def ancestors(rows):
    from referee import FowBoard
    previous = None; applied = 0; after_interruption = 0; novel = 0
    for row in rows:
        report = row['rootReuse']
        if report.get('applied'):
            assert previous is not None and previous['ply']+2==row['ply']
            proof = row['rootReuseProof']
            assert proof['action']==previous['move']
            assert proof['iterations']>=32 and proof['iterations'] & (proof['iterations']-1)==0
            assert proof['iterations']<=previous['iterations']
            roots = {FowBoard(fen).fen(en_passant='xfen') for fen in previous['roots']}
            for path in proof['paths']:
                assert math.isfinite(path['mass']) and path['mass']>0
                assert FowBoard(path['root']).fen(en_passant='xfen') in roots, 'Forecast has no searched ancestor'
            assert len(proof['paths'])<=1024
            applied += 1
            after_interruption += bool(previous['searchInterrupted'])
            novel += len(set(row['roots'])-set(report['freshRoots']))
        previous = row
    return dict(applied=applied, followingInterruptedSearch=after_interruption, novelRootOccurrences=novel)


def check(spec, replay, groups, summary, recorded):
    sides = [spec['color'], 'black' if spec['color']=='white' else 'white']
    replay_truth(replay,spec)
    audit(replay,dict(zip(sides,groups)),dict.fromkeys(sides,8192),spec)
    assert (summary['seed'],summary['color'],summary['stage'])==(spec['seed'],spec['color'],'screen')
    assert summary['strengthEvidence'] is True and summary['evidenceHost']=='macOS' and summary['linuxValidated'] is False
    assert summary['result']==replay['result'] and summary['reason']==replay['reason']
    assert not summary['failure'] and summary['plies']==len(replay['frames'])-1
    score = .5 if replay['result']=='1/2-1/2' else float(replay['result']==('1-0' if spec['color']=='white' else '0-1'))
    assert summary['score']==score and recorded['summary']==summary
    assert recorded['passed'] and not recorded['errors']
    for i,rows in enumerate(groups):
        assert rows
        for row in rows:
            assert row['error'] is None and row['virtualBytes']==0
            assert row['uci']['restarts']==row['uci']['hardKills']==0
            assert len(row['roots'])<=32 and row['currentWorlds']<=262144
            assert 'timingProfile' not in row and 'lazyMaterial' not in row
            if i==0: assert 0<=row['rootReuse']['overheadSeconds']<=.035
            else: assert 'rootReuse' not in row and 'rootReuseProof' not in row
    ancestry = ancestors(groups[0]); proven = lineage(replay,groups[0],sides[0])
    assert recorded['independentlyVerifiedCarriedRoots']==proven and recorded['appliedDecisions']==ancestry['applied']
    decisions = [len(g) for g in groups]
    emergencies = [sum(r['source']=='emergency' for r in g) for g in groups]
    incomplete = [sum(r['guardIncomplete'] for r in g) for g in groups]
    assert recorded['decisions']==decisions and recorded['emergencies']==emergencies and recorded['incompleteGuards']==incomplete
    return dict(seed=spec['seed'],color=spec['color'],score=score,decisions=decisions,emergencies=emergencies,
        incompleteGuards=incomplete,carriedRootOccurrences=proven,**ancestry)


def load(reader,base,spec):
    folder = base/f"screen-{spec['seed']}-{spec['color']}"
    replay = reader.read(folder/'replay.json')
    groups = [[json.loads(s) for s in reader.raw(folder/(role+'.jsonl')).splitlines()] for role in ('candidate','parent')]
    summary = reader.read(folder/'summary.json'); recorded = reader.read(folder/'audit.json')
    assert reader.read(folder/'result.json')==recorded
    return replay,groups,summary,recorded


def review(plan,out):
    reader = Reader(); target = reader.read(plan['targetProtocol']); base = ROOT/target['output']
    state = reader.read(base/'progress.json'); assert state['status']=='completed' and state['active'] is None
    assert reader.read(base/'protocol.json')==target
    specs = schedule(target)
    assert [a['id'] for a in state['attempts']]==['contracts']+[f"screen-{s['seed']}-{s['color']}" for s in specs]
    assert all(a['status']=='completed' and a['returncode']==0 and a['error'] is None and a['peakRssBytes']<6*1024**3 for a in state['attempts'])
    for name,digest in target['hashes'].items():
        assert sha(ROOT/name)==digest,name
        if name.startswith('benchmarks/'): assert sha(base/'source-snapshot'/name)==digest,name
    manifest = reader.read(target['manifest'])
    for name,digest in manifest['nativeModuleHashes'].items(): assert sha(name)==digest
    assert sha(manifest['stockfish'])==manifest['stockfishSha256'], 'Frozen evaluator changed'
    identity = reader.read(base/'candidate-identity.json')
    assert identity['sourcePins']==target['hashes'] and identity['nativeModuleHashes']==manifest['nativeModuleHashes']
    assert identity['protocolSha256']==sha(ROOT/plan['targetProtocol'])
    assert identity['safetyGateSha256']==sha(ROOT/target['safetyGate'])
    assert identity['safetyReviewSha256']==sha(ROOT/target['safetyReview'])
    assert identity['defaultChanged'] is identity['linuxValidated'] is False
    total = summarize(base,specs,state['attempts'][1:]); gate = reader.read(base/'gate.json')
    assert total==reader.read(base/'screen-summary.json')==gate['summary']
    assert not total['partial'] and total['cleanAudits'] and total['completedGames']==24
    assert total['technicalFailures']==total['forfeits']==0
    games = []; first = None; first_spec = None
    for spec in specs:
        data = load(reader,base,spec); result = check(spec,*data); games.append(result)
        folder = base/f"screen-{spec['seed']}-{spec['color']}"; commands = []
        for i,arm in enumerate(('reuse','parent')):
            commands.append([manifest['pythonPath'],str(ROOT/'benchmarks/misty_root_reuse/local_wire.py'),
                '--arm',arm,'--bounded','--king-guard','--deadline-contract','--seed',str(spec['seed']+1000000*i),
                '--stockfish',manifest['stockfish'],'--metrics',str(folder/('candidate.jsonl' if i==0 else 'parent.jsonl'))])
        assert reader.read(folder/'commands.json')==(commands if spec['color']=='white' else commands[::-1])
        if first is None and result['applied']:
            first,first_spec = data,spec
    assert first is not None
    rejected = []
    for kind in ('score','clock','view','outcome','forfeit','ancestry','proof-prefix','proof-action','proof-mass','fresh-component','root-count','mixed-feature'):
        data = deepcopy(first); replay,groups,summary,recorded = data
        row = next(r for r in groups[0] if r['rootReuse'].get('applied'))
        if kind=='score': summary['score']=(summary['score']+.5)%1.5
        elif kind=='clock': row['budgetSeconds']+=1
        elif kind=='view': replay['frames'][1]['white']='?'*64
        elif kind=='outcome': replay['reason']='fabricated result'
        elif kind=='forfeit': replay['failedSide']='black'
        elif kind=='ancestry': row['rootReuseProof']['paths'][0]['root']='8/8/8/8/8/8/8/8 w - - 0 1'
        elif kind=='proof-prefix': row['rootReuseProof']['prefix'][0][1]='?'*64
        elif kind=='proof-action': row['rootReuseProof']['action']='a1a8'
        elif kind=='proof-mass': row['rootReuseProof']['paths'][0]['mass']=-1.
        elif kind=='fresh-component': row['rootReuse']['freshRoots'][:16]=row['rootReuse']['freshRoots'][:16][::-1]
        elif kind=='root-count': row['roots'].append(row['roots'][0])
        elif kind=='mixed-feature': row['timingProfile']={}
        try: check(first_spec,*data)
        except (AssertionError,KeyError,ValueError,TypeError): rejected.append(kind)
        else: raise AssertionError('Corruption accepted: '+kind)
    points = sum(g['score'] for g in games)
    assert points==total['points'] and gate['passed']==(points>=target['minimumPoints'])
    assert gate['protocolSha256']==identity['protocolSha256'] and gate['sourcePins']==len(target['hashes'])
    assert not gate['linuxValidated'] and not gate['goalComplete']
    save(out/'audit.json',dict(passed=True,advanced=gate['passed'],points=points,games=games,
        candidateSourcePins=len(target['hashes']),stockfishVerified=True,rejectedCorruptions=rejected,
        inputHashes=reader.hashes,gateSha256=sha(base/'gate.json'),protocolSha256=sha(ROOT/plan['targetProtocol']),
        evidenceHost='macOS',linuxValidated=False,goalComplete=False,promotion=False,newGames=0))


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan',type=Path,required=True); p.add_argument('--check',action='store_true')
    a = p.parse_args(); plan = json.loads(a.plan.read_text()); target = json.loads((ROOT/plan['targetProtocol']).read_text())
    assert json.loads((ROOT/target['output']/'progress.json').read_text())['status']=='completed','Screen still live/incomplete'
    if a.check: review(plan,ROOT/plan['output']); return
    with locked_job(a.plan) as job:
        job.run('review',[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--check'],plan['wallSeconds']-10)


if __name__=='__main__':main()
