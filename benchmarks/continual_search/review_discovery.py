"""Closed-artifact audit using only the official referee, no bot execution."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'vendor/mit-starter'),str(ROOT)]
import chess
from referee import FowBoard, fow_moves, observation


def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def loses(fen,move,side):
    b=FowBoard(fen); b.push(move)
    if b.king(not side) is None: return False
    king=b.king(side)
    assert king is not None
    # Independent of the selector's attacker bitmap: enumerate official legal
    # fog replies and look for the actual royal capture.
    return any(m.to_square==king for m in fow_moves(b))


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True);a=ap.parse_args();p=read(a.plan);out=ROOT/p['output']
    assert read(out/'protocol.json')==p
    assert not read(out/'terminal.json')['failed'] and not (out/'failure.json').exists()
    before=read(out/'inputs-before.json');after=read(out/'inputs-after.json');assert before==after
    manifest=read(out/'frozen-manifest.json');assert manifest['hashes']==before
    assert manifest['protocolSha256']==sha(a.plan)
    assert all(sha(ROOT/f)==h for f,h in p['hashes'].items())
    assert all(before[f]==h for f,h in p['hashes'].items())
    checks=read(out/'contracts/result.json');assert checks['passed']
    rows=[];timings=[];new_support=0;changed=0;improved=0;worse=0;harm=0
    for index,case in enumerate(p['cases']):
        folder=out/f'case-{index}'; result=read(folder/'result.json');assert result['passed']
        feature=read(ROOT/case['path']);side=feature['side']=='white';worlds=read(folder/'belief-worlds.json')
        assert len(set(worlds))==len(worlds)
        assert all(observation(FowBoard(f),side)==feature['observations'][-1] for f in worlds)
        cache={}
        def count(move,subset):
            uci=move.uci()
            return sum(cache.setdefault((f,uci),loses(f,move,side)) if (f,uci) not in cache else cache[(f,uci)] for f in subset)
        arms={};initial_moves=[];initial_policies=[];initial_roots=[];probes=[]
        for arm in case['order']:
            selection=read(folder/(arm+'-selection.json'));decision=read(folder/(arm+'-decision.json'))
            first=read(folder/(arm+'-initial.json'));audit=read(folder/(arm+'-audit.json'));r=decision['report']
            roots=selection['initialFens'];added=selection['selected'];probe=selection['probe']
            assert set(roots)<=set(worlds) and len(roots)==min(p['roots'],len(worlds))
            assert len(probe)==min(p['probeLimit'],len(worlds)-len(roots))
            assert len(probe)==len(set(probe)) and set(probe)<=set(worlds)-set(roots)
            assert len(added)==len(set(added)) and set(added)<=set(probe)
            assert len(added)==(0 if arm=='unchanged' else min(p['additions'],len(probe)))
            support=roots+added;move=chess.Move.from_uci(decision['move']);initial=chess.Move.from_uci(first['move'])
            legal={m.uci() for m in fow_moves(FowBoard(roots[0]))}
            assert move.uci() in legal and set(r['policy'])==legal
            assert all(math.isfinite(v) and v>=0 for v in r['policy'].values())
            assert math.isclose(math.fsum(r['policy'].values()),1.,abs_tol=1e-10)
            assert decision['move']==min(r['policy'],key=lambda m:(-r['policy'][m],m))
            assert first['report']['iterations']==p['initialIterations'] and r['iterations']==p['refineIterations']
            assert not first['report']['deadline'] and not r['deadline']
            assert r['newRoots']==len(added) and r['currentRoots']==len(support)
            assert all(abs(v-1/len(support))<1e-12 for v in r['groupPrior'])
            assert audit['sfRestarts']==audit['hardKills']==0 and audit['transfer']['passed']
            assert count(initial,roots)==audit['initialRootDanger']
            assert count(initial,probe)==selection['witnessCount']
            assert count(initial,added)==audit['addedInitialDanger']
            assert count(initial,worlds)==audit['initialBeliefDanger']
            assert count(move,worlds)==audit['finalBeliefDanger']
            fraction=math.fsum(prob*count(chess.Move.from_uci(m),worlds) for m,prob in r['policy'].items() if prob>0)/len(worlds)
            assert math.isclose(fraction,audit['policyBeliefDanger'],abs_tol=1e-10)
            if arm=='directed':
                assert audit['addedInitialDanger']==min(selection['witnessCount'],len(added))
            assert first['report']['seconds']<p['searchSeconds'] and r['seconds']+selection['seconds']<p['searchSeconds']
            for phase in ('initialSeconds','discoverySeconds','refineSeconds'): assert math.isfinite(audit[phase]) and audit[phase]>=0
            startup=read(folder/(arm+'-startup.json'));assert startup['passed']
            initial_moves.append(initial.uci());initial_policies.append(first['report']['policy']);initial_roots.append(roots);probes.append(probe)
            timings.append(dict(case=case['id'],arm=arm,total=audit['initialSeconds']+audit['discoverySeconds']+audit['refineSeconds'],discovery=audit['discoverySeconds']))
            arms[arm]=audit
        assert len(set(initial_moves))==1 and all(x==initial_policies[0] for x in initial_policies)
        assert all(x==initial_roots[0] for x in initial_roots) and all(x==probes[0] for x in probes)
        d=arms['directed'];u=arms['random'];b=arms['unchanged']
        new_support+=d['initialRootDanger']==0 and d['addedInitialDanger']>0
        changed+=d['move']!=u['move'];improved+=d['finalBeliefDanger']<u['finalBeliefDanger']
        worse+=d['finalBeliefDanger']>u['finalBeliefDanger'];harm+=u['finalBeliefDanger']==0 and d['finalBeliefDanger']>0
        rows.append(dict(case=case['id'],worlds=len(worlds),initial=d['initialBeliefDanger'],unchanged=b['finalBeliefDanger'],random=u['finalBeliefDanger'],directed=d['finalBeliefDanger'],addedWitnesses=d['addedInitialDanger'],initialSampleDanger=d['initialRootDanger']))
    delta=sum((r['random']-r['directed'])/r['worlds'] for r in rows)
    passed=new_support>=1 and changed>=1 and improved>=1 and delta>0 and harm==0
    gate=read(out/'gate.json');assert gate['passed']==passed and gate['comparisons']==rows
    assert gate['newlySupportedCases']==new_support and gate['changedActions']==changed
    assert gate['improvedCases']==improved and gate['regressedCases']==worse and gate['newDangerFromSafeRandom']==harm
    value=dict(artifactAuditPassed=True,mechanismGatePassed=passed,localPins=len(p['hashes']),remotePins=len(before),
        checkedCases=len(rows),decisions=3*len(rows),newlySupportedCases=new_support,changedActions=changed,
        improvedCases=improved,regressedCases=worse,newDangerFromSafeRandom=harm,comparisons=rows,timings=timings,
        strengthEvidence=False,nativeStructureChecks='Remote assertions on frozen native binary; not reexecuted locally.',
        independentRefereeReplyEnumeration=True,fullPrivateHistoryEnumeration='Remote exact qualified enumerator; locally checked current observations only.')
    with a.output.open('x') as f:json.dump(value,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in value.items() if k not in ('comparisons','timings')},indent=2))


if __name__=='__main__':main()
