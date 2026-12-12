"""Fixed-private-input comparison; not original guard replay or strength evidence."""
import argparse
from datetime import datetime,timezone
import json
import math
from pathlib import Path
import random
import statistics
import sys
import time
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.sketch5_parallel import run_logged,save,sha


def read(p):return json.loads(Path(p).read_text())


def select(plan):
    import chess
    from referee import FowBoard,observation
    from benchmarks.misty_bridge.adapter import PrivateHistory
    base=ROOT/plan['sourceOutput'];groups=read(base/'screen-summary.json')['games'];cases=[];inventory=[]
    for opponent in plan['opponents']:
        for side in ('white','black'):
            game=next(g for g in groups[opponent] if g['color']==side)
            path=base/game['replay'];replay=read(path)
            rows=[json.loads(l) for l in path.with_name(path.stem+'-metrics.jsonl').read_text().splitlines()]
            history=PrivateHistory(side=='white');last=-1;large=[];small=[]
            for row in rows:
                while last<row['ply']:
                    last+=1;history.accept(replay['frames'][last][side])
                guards=[g for g in row['guards'] if g['name']=='_catastrophe_prune']
                if not row['roots'] or not guards or not (row.get('kingGuard') or {}).get('completed'):continue
                values=row['kingGuard']['values'];move=guards[0]['input'];legal={m.uci() for m in history.legal_moves()}
                if move not in values or move not in legal or not values:continue
                assert set(values)<=legal and all(math.isfinite(v) for v in values.values())
                for fen in row['roots']:
                    b=FowBoard(fen);assert b.turn==(side=='white') and observation(b,side=='white')==history.current
                case=dict(id=f"{opponent}-{game['seed']}-{side}-{row['ply']}",side=side,ply=row['ply'],
                    roots=row['roots'],observation=history.current,move=move,values=values,
                    legal=sorted(legal),reportedWorlds=row['currentWorlds'])
                if row['currentWorlds']>=800:large.append(case)
                elif row['currentWorlds']<=100:small.append(case)
            # Fixed quantiles, deduplicated; unavailable contexts are counted.
            li=sorted({round(i*(len(large)-1)/3) for i in range(4)}) if large else []
            si=sorted({0,len(small)-1}) if small else []
            selected=[dict(c,group='large') for c in (large[i] for i in li)]+[dict(c,group='small') for c in (small[i] for i in si)]
            cases+=selected;inventory.append(dict(opponent=opponent,side=side,seed=game['seed'],largeAvailable=len(large),smallAvailable=len(small),selected=[c['id'] for c in selected]))
    return cases,inventory


class Pool:
    def __init__(self,case):self.fens=tuple(case['roots']);self.size=case['reportedWorlds'];self.calls=[]
    def sample_root_fens(self,*,n,rng):
        # Explicit finite saved-root proxy. Reported support controls the policy
        # threshold; this does not reconstruct the original 1000-world sample.
        self.calls.append(n)
        return [self.fens[i] for i in rng.sample(range(len(self.fens)),min(n,len(self.fens)))]


def analyze(plan,out):
    build=ROOT/plan['build'];sys.path[:0]=[str(build/'native'),str(build/'source/src')]
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(read(ROOT/plan['manifest'])['stockfish'],enabled=True)
    import chess
    import fow_bounded as runtime
    from fow_chess import engine_v2
    from fow_chess.engine_profile import PROFILES
    from fow_chess.cfr import gt_cfr
    from fow_chess.cfr.leaf_eval import king_capture_imminent
    from benchmarks.misty_fixed_material.policy import configure_engine
    from benchmarks.misty_catastrophe_shortcircuit.patch import make_shortcircuit
    PROFILES['v1.6'].apply_process_flags()
    fn=make_shortcircuit(engine_v2)
    case_inputs,inventory=select(plan)
    save(out/'inputs.json',dict(cases=case_inputs,inventory=inventory,refereeTruthIncluded=False))
    records=[]

    def invoke(case,enabled,style,seed):
        engine=SimpleNamespace(enumerator=Pool(case),perspective=case['side']=='white',rng=random.Random(seed),
            _hv_prune_adaptive=True,_hv_prune_tau=12.,_hv_prune_pref=100.,_hv_prune_pmax=8.,_hv_prune_king_floor=.02)
        before=dict(vars(engine));configure_engine(engine,enabled)
        if not enabled:assert vars(engine)==before
        move=chess.Move.from_uci(case['move']);values={chess.Move.from_uci(m):v for m,v in case['values'].items()}
        strategy={move:1.} if style=='point' else {m:1/len(values) for m in values}
        start=time.monotonic()
        with runtime.Turn(start+30,start+30,case['ply'],case['id'],phase='commit') as turn:
            chosen=fn(engine,move,values,.12,strategy)
        assert len(turn.guards)==1 and turn.guards[0]['completed']
        assert chosen.uci() in case['legal']
        return dict(move=chosen.uci(),rng=repr(engine.rng.getstate()),samples=engine.enumerator.calls,
                    seconds=time.monotonic()-start)

    def risk(case,key):
        move=chess.Move.from_uci(key);used=king=0;losses=[]
        for fen in case['roots']:
            b=chess.Board(fen)
            if move not in b.pseudo_legal_moves and move not in b.legal_moves:continue
            used+=1;victim=b.piece_at(move.to_square);credit=gt_cfr._SEE_VAL[victim.piece_type] if victim else 0
            b.push(move)
            if king_capture_imminent(b,case['side']=='white') is not None:king+=1;losses.append(0.);continue
            gross=gt_cfr._max_opponent_material_gain(b,case['side']=='white',500);loss=gross-credit
            losses.append(float(loss) if loss>=500 or (gross>=500 and loss>=300) else 0.)
        assert used==len(case['roots'])
        return dict(used=used,king=king,kingFraction=king/used,expectedFlaggedMaterialCp=statistics.mean(losses))

    for index,case in enumerate(case_inputs):
        for style in ('point','uniform'):
            seed=plan['seedStart']+2*index+(style=='uniform')
            parent=invoke(case,False,style,seed);off=invoke(case,False,style,seed)
            assert all(parent[k]==off[k] for k in ('move','rng','samples'))
            candidate=invoke(case,True,style,seed)
            if case['group']=='small':assert all(parent[k]==candidate[k] for k in ('move','rng','samples'))
            old=risk(case,parent['move']);new=risk(case,candidate['move'])
            records.append(dict(id=case['id'],group=case['group'],style=style,reportedWorlds=case['reportedWorlds'],
                proxyRoots=len(case['roots']),parent=parent,candidate=candidate,parentRisk=old,candidateRisk=new,
                changed=parent['move']!=candidate['move']))
        save(out/'comparisons.json',records)
    changed=[r for r in records if r['changed']]
    reduced=sum(r['candidateRisk']['expectedFlaggedMaterialCp']<r['parentRisk']['expectedFlaggedMaterialCp'] for r in changed)
    raised_king=sum(r['candidateRisk']['king']>r['parentRisk']['king'] for r in changed)
    gate=dict(passed=bool(reduced) and raised_king==0,integrityPassed=True,cases=len(case_inputs),comparisons=len(records),
        changed=len(changed),lowerFlaggedMaterialRisk=reduced,increasedKingRisk=raised_king,defaultOffParity=True,
        smallSupportParity=True,privateInputSha256=sha(out/'inputs.json'),newGames=0,strengthEvidence=False,
        limitations=plan['limitations'])
    save(out/'gate.json',gate)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--child-output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    if a.child_output:analyze(plan,a.child_output);return
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False);save(out/'protocol.json',plan)
        def verify():
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            for name,digest in read(ROOT/plan['runtimeManifest'])['hashes'].items():assert sha(ROOT/name)==digest,name
        try:
            verify();assert read(ROOT/plan['prerequisite'])['passed']
            save(out/'progress.json',dict(status='running',checkedAt=datetime.now(timezone.utc).isoformat()))
            result=run_logged([sys.executable,__file__,'--plan',a.plan.resolve(),'--child-output',out/'analysis'],
                out/'analysis',0,timeout=plan['wallSeconds'],slot_fd=fd)
            assert result['returncode']==0 and result['peakProcessTreeRssBytes']<6*1024**3
            verify();gate=read(out/'analysis/gate.json');save(out/'gate.json',gate)
            save(out/'progress.json',dict(status='completed',gatePassed=gate['passed'],newGames=0,checkedAt=datetime.now(timezone.utc).isoformat()))
        except BaseException as exc:
            save(out/'failure.json',dict(passed=False,error=repr(exc)));raise


if __name__=='__main__':main()
