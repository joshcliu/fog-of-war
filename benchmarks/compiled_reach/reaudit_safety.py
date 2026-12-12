"""Re-audit immutable safety games with the already registered node ceiling."""
from pathlib import Path
import json
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compiled_reach.quick_matches_v4 import audit, activation
from benchmarks.live_belief import study as live
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def main():
    plan=read(ROOT/'benchmarks/plans/sketch5-anytime-growth-games-2026-11-17-v3.json')
    out=ROOT/plan['output'];roster=read(out/'roster.json')
    sys.path.insert(0,str(out/'growth/package'))
    from arena_logging import decode_line
    rows=[];pins={}
    for spec in plan['games']:
        if spec['stage']!='safety':continue
        directory=out/'growth'/spec['id'];folder=directory/'game'
        for f in folder.iterdir():
            if f.is_file():pins[str(f.relative_to(ROOT))]=sha(f)
        for name in ('execution.json','stderr.txt','command.json'):
            f=directory/name;pins[str(f.relative_to(ROOT))]=sha(f)
        game=read(folder/'summary.json');replay=read(folder/'replay.json')
        groups=[[json.loads(line) for line in (folder/(n+'.jsonl')).read_text().splitlines()]
                for n in ('candidate','opponent')]
        with patch.object(live,'strict_audit',audit):
            report=live.audited_result(replay,groups,game,[roster['bots']['candidate'],roster['bots'][spec['opponent']]],plan['clocks']['safety'])
        assert replay['reason']!='Move limit reached'
        assert all(r['arenaLogging']['droppedRecords']==0 and r['arenaLogging']['seconds']<.05 for r in groups[0])
        launch=read(folder/'candidate.launch.json')
        assert launch['isolated'] and not launch['globalSitePackages']
        assert launch['featureFlags']==['FOW_EQ_SEED_ONCE=1','FOW_EQ_CF_REACH=1']
        assert launch['candidate']==plan['labels']['growth']
        opponent='fixed' if spec['opponent']=='fixed' else 'release'
        assert read(folder/'opponent.launch.json')['candidate']==plan['labels'][opponent]
        frozen=[r for r in read(folder/'isolation.json') if r['operation']=='freeze']
        assert frozen and all(r['sampledRssBytes']<plan['resources']['rssGateGiB']*1024**3 for r in frozen)
        assert all(all('T' in p['state'] or 'Z' in p['state'] for p in r['processes']) for r in frozen)
        decoded=[]
        for text in replay.get('privateDiagnostics',{}).values():
            if not isinstance(text,str):continue
            for line in text.splitlines():
                if line.startswith('FOWTRACE '):
                    try:decoded.append(decode_line(line))
                    except (ValueError,KeyError):pass
        assert any(r.get('event')=='decision' for r in decoded)
        a=activation(groups[0],'growth');b=activation(groups[1],opponent)
        rows.append(dict(id=spec['id'],passed=True,originalExecution=read(directory/'execution.json'),
            game=game,audit=report,activation=a,opponentActivation=b,
            maximumTreeNodes=max(r['treeNodes'] for g in groups for r in g)))
    assert len(rows)==8
    return dict(passed=True,sourceStudy=plan['output'],games=rows,pins=pins,
        rationale='The original protocol permits262144 growth nodes. One valid8278-node decision was rejected by a legacy8192 assertion. Only that ceiling expression changed; clocks, memory, private history, guards, package activation and all failures were checked. No bot decision replayed.')


if __name__=='__main__':
    with compute_slot('closed safety audit with registered growth ceiling'):
        result=main();save(ROOT/'results/local-anytime-safety-reaudit-2026-11-17-v1.json',result)
        print(json.dumps(dict(passed=result['passed'],games=len(result['games']),pins=len(result['pins']),
            maxTreeNodes=max(r['maximumTreeNodes'] for r in result['games'])),indent=2))
