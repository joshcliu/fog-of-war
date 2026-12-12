"""Read-only independent checks of completed exploration artifacts."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def read(p): return json.loads(Path(p).read_text())


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True);args=ap.parse_args()
    from referee import FowBoard, observation, fow_moves
    plan=read(args.plan);p=ROOT/plan['output'];gate=read(p/'gate.json')
    before=read(p/'inputs-before.json');after=read(p/'inputs-after.json')
    assert before==after==read(p/'frozen-manifest.json')['hashes']
    assert all(hashlib.sha256((ROOT/f).read_bytes()).hexdigest()==h for f,h in plan['hashes'].items())
    job=next(j for j in read(ROOT/'results/remote-status.json')['jobs'] if j['id']==plan['id'])
    assert job['status']=='completed' and job['exitCode']==0 and not job['processPresent']
    cases=[]
    for i,spec in enumerate(plan['cases']):
        feature=read(ROOT/spec['path']);side=feature['side']=='white'
        roots=read(p/f'case-{i}/root-inputs.json');view=feature['observations'][-1]
        assert roots['privateView']==view
        legal={m.uci() for m in fow_moves(FowBoard(roots['fens'][0]))}
        for fen in roots['fens']:
            b=FowBoard(fen);assert observation(b,side)==view
            assert {m.uci() for m in fow_moves(b)}==legal
        # Only this audit opens the original referee replay. The probe input
        # has observations and own moves, never these complete board frames.
        source=spec['id'].rsplit('-ply',1)[0]
        replay=read(ROOT/'results/sketch5-continual-fullgame-2026-11-11-v3'/source/'game/replay.json')
        assert feature['observations']==[f[feature['side']] for f in replay['frames'][:feature['ply']+1]]
        assert feature['ownMoves']=={str(t):replay['frames'][t+1]['move'] for t in range(feature['ply']) if t%2==(0 if side else 1)}
        assert read(p/f'case-{i}/result.json')['passed'];audits=[]
        for arm in ('aliased','balanced'):
            decision=read(p/f'case-{i}/{arm}-decision.json');s=decision['report']
            a=read(p/f'case-{i}/{arm}-audit.json');assert read(p/f'case-{i}/{arm}-startup.json')['passed']
            assert s['iterations']==plan['iterations'] and not s['deadline'] and set(s['policy'])==legal
            assert all(math.isfinite(x) and x>=0 for x in s['policy'].values())
            assert math.isclose(sum(s['policy'].values()),1.,abs_tol=1e-10)
            assert decision['move']==min(legal,key=lambda m:(-s['policy'][m],m))
            services=s['rootRoleServices'];assert sum(sum(x) for x in services.values())==plan['iterations']
            if arm=='balanced':assert all(abs(x[0]-x[1])<=1 and min(x)>0 for x in services.values())
            expected={}
            for move in legal:
                n=0
                for fen in roots['fens']:
                    b=FowBoard(fen);b.push_uci(move)
                    if b.king(not side) is not None:
                        king=b.king(side);n+=king is None or b.is_attacked_by(not side,king)
                expected[move]=n
            assert expected==a['rootDangerByAction'] and expected[decision['move']]==a['selectedRootDangerCount']
            assert 0<=a['selectedBeliefDangerCount']<=a['worlds']
            assert a['sampledRoots']==len(roots['fens'])
            audits.append({k:a[k] for k in ('arm','move','worlds','sampledRoots','selectedRootDangerCount',
                'selectedBeliefDangerCount','nodes','frontier','exposedNodes','exposedExpanded','incorrectExposedFrontierValues')})
        cases.append(dict(id=spec['id'],arms=audits))
    result=dict(artifactAuditPassed=True,mechanicsGatePassed=gate['passed'],strengthEvidence=False,
        job=job,sourcePins=len(plan['hashes']),unchangedRemoteHashes=len(before),cases=cases,gate=gate,
        reviewedAt=datetime.now(timezone.utc).isoformat(),limitations=[
        'Full-belief danger counts derive from twice-reconstructed qualified native beliefs; reviewer independently checked sampled danger/private actions, not a second full-history enumeration.',
        'Cold historical fixed-work probes do not recreate the original timed roots/tree or establish strength.',
        'Strict near-unit rejection is possible; original crash magnitude is unknown.'])
    with args.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(dict(review=str(args.output),passed=True,cases=len(cases),sourcePins=len(plan['hashes']),
        remoteHashes=len(before),roleCoverageImproved=gate['roleCoverageImprovedCases'],changedActions=gate['changedActions'])))


if __name__=='__main__':main()
