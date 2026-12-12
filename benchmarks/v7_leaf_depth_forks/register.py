"""Freeze a disjoint two-color panel to isolate Stockfish horizon at the frontier."""
from pathlib import Path
import hashlib,json
from benchmarks.v7_fresh_grid.register import fresh_openings
from benchmarks.v8_reply_depth_factorial.register import JOB as AFTER,ROOT,PLANS

HERE=Path(__file__).resolve().parent
JOB='sketch5-v7-frontier-leaf-depth-forks-2026-11-27-v1'


def register():
    parent=PLANS/(AFTER+'.json')
    old=json.loads(parent.read_bytes())
    plan={k:old[k] for k in ('clock','frozenExperiment','opponent','stockfish','modelPython','release','example',
                             'baseLaboratory','hashes','remoteHashes','resources','privateFixtures')}
    for f in [parent,*sorted(HERE.iterdir())]:
        if f.is_file():plan['hashes'][str(f.relative_to(ROOT))]=hashlib.sha256(f.read_bytes()).hexdigest()
    starts=[]
    for seed in range(3091427111,3091427115):
        for op in fresh_openings(seed):
            if op not in starts:starts.append(op)
    assert len(starts)>=24
    plan.update(id=JOB,output='results/'+JOB,runner='benchmarks/v7_leaf_depth_forks/study.py',queuedAfter=AFTER,
        qualificationSeed=3091489109,bootstrapSeed=3091499107,
        origins=[dict(block=b,side=c,turn=(10,14,18,22)[(b//2)%4],seed=3091069121+4096*b,
                      opening=starts[b//2] if b%2 else []) for b in range(48) for c in (0,1)],
        question='Do deeper full-board cutoff values improve the move chosen by fog-aware search at the same tree and strategy update count?',
        design='96 independent scheduled private decisions at 180+2, both seats in 24 natural and 24 fresh prescribed four-ply blocks against submitted v7. Fork only after a completed ordinary decision from v7 itself. Both branches share the full private input, current roots and tree, clocks, and coupled action draw. No root or tree expansion or new board sampling.',
        method='Select up to 32 distinct expanded parent nodes with nonterminal unevaluated-in-depth children (existing frontier leaves). Weighted draw without replacement using group reach times root chance, propagated with 90% information-set strategy and 10% uniform exploration per edge. Rescore the same existing leaf children using Stockfish 14 MultiPV depth 1 or depth 4. Cold evaluator caches in both branches, same cp-to-value mapping, exact terminal/repetition treatment, and inherited castling handling. Only PV scores from the requested depth are accepted. Preserve internal descendants, terminal leaves, information sets, regrets and all unselected leaf values. After substitution both branches run exactly 64 solver passes, followed by v7 purification. Record the entire selected-layout fingerprint, changed-score fingerprint, leaf count, UCI calls and elapsed time.',
        scope='Depth refers to the perfect-information evaluator at a hypothetical board. Opponent actions elsewhere in the fog tree retain v7 private histories. Interventions are uncharged in this diagnostic. One ordinary-v7 terminal continuation per distinct chosen move with identical starting clocks and seeds. Agreements share an outcome. Do not infer value at the real deployment cost.',
        qualification='Pin inputs, verify fixed-work release and forkable-opponent parity, repeat both arms in both colors, require identical frontier fingerprints/counts and different depth-1 vs depth-4 leaf scores. Failed UCI transactions or provenance hold the field. No replacement games. CPU affinity, 24 GiB per-family watchdog and source/compute locks inherited.',
        gate='Primary is depth4 minus depth1 terminal points per scheduled origin. Report stratified paired two-color block bootstrap 95% interval, 20,000 draws, clocks, differing actions and paired wins saved/cost. No-fork opportunities have zero contrast. Integrity failures remain missing and hold the study. Require all 96 receipts, >=72 enrolled, >=12 changed actions, zero forfeits and positive paired lower bound to nominate a separate fresh clock-charged test.')
    with (PLANS/(JOB+'.json')).open('x') as f:json.dump(plan,f,indent=2);f.write('\n')


if __name__=='__main__':register()
