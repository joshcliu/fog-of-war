"""Locate available checking wins in the actual postgame positions and compare played replies."""
from collections import Counter
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from referee import FowBoard,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.forcing_lines.kernel import Finder
from benchmarks.forcing_lines.oracle import evaluate,mover_result
from benchmarks.submission_composition.study import read,save,sha


def inspect(p):
    out=ROOT/p['output']
    ref=read(out/'terminal-audit.json')
    lib=ROOT/'results/local-two-check-qualification-2026-11-17-v1/forcing.so'
    assert sha(lib)==read(lib.with_name('qualification.json'))['librarySha256']
    engine=Finder(lib)
    results=[]
    stats=Counter()
    sources={k:read(ROOT/v) for k,v in p['panels'].items()}
    for case,filename in zip(ref['cases'],p['inputs'],strict=True):
        req=read(ROOT/filename)
        plan=sources[case['panel']]
        origin=plan['cases'][str(case['origin'])]
        board=FowBoard()
        for event in read(ROOT/plan['discovery']/origin['id']/'prefix.json'):
            board.push_uci(event['move'])
        view=observation(board,board.turn)
        assert view==req['private']['observations'][-1]
        fen=board.fen(en_passant='fen',promoted=True)
        for j,own in enumerate(req['actions']):
            stats['actionPositions']+=1
            after=board.copy(stack=False);after.push_uci(own)
            if mover_result(after,after.turn) is not None:
                stats['terminalImmediately']+=1
                continue
            offer=engine.search([fen],view,own)
            script=offer['script']
            if not script[0]:
                continue
            assert evaluate([fen],own,script)['shared']==1
            stats['positionsWithTactic']+=1
            proposals=[]
            for job in plan['jobs']:
                if job['parent']!=case['origin'] or job['action']!=j:
                    continue
                path=ROOT/plan['output']/f"branch-{job['index']:04d}"
                with (path/'moves.jsonl').open() as f:
                    seq=[json.loads(line)['move'] for _,line in zip(range(5),f)]
                assert seq[0]==own and len(seq)>=2
                # Test the observed attacker prefix with either its own second move or the one-step finish.
                played=[seq[1],seq[3] if len(seq)>3 else '']
                actual=evaluate([fen],own,played)['shared']==1 or evaluate([fen],own,[played[0],''])['shared']==1
                finished=read(path/'result.json')
                early=finished['reason']=='King capturable' and finished['plies']<=5 and finished['result']==('0-1' if board.turn else '1-0')
                proposals.append(dict(opponent=job['opponent'],repeat=job['repeat'],moves=seq,certified=actual,earlyWin=early,folder=str(path.relative_to(ROOT))))
                stats['opportunities']+=1;stats['executedCertificate']+=actual;stats['earlyWins']+=early
            assert len(proposals)==8
            results.append(dict(panel=case['panel'],index=case['index'],option=j,own=own,attackerScript=script,
                                privateForecast=case['labels'][j] if case['labels'] else None,branches=proposals))
    return dict(source=sha(out/'terminal-audit.json'),counts=dict(stats),cases=results)


if __name__=='__main__':
    p=read(sys.argv[1])
    with compute_slot('audit available attacks on actual replay boards after private choices were sealed'):
        result=inspect(p)
        path=ROOT/p['output']/'postgame-attacks.json'
        if path.exists():assert read(path)==result
        else:save(path,result)
        print(result['counts'])
