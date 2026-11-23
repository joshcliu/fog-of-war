"""Select unseen replay families using opening prefixes and metadata only."""
from collections import Counter
import gzip
import json
from pathlib import Path
from benchmarks.v6_invisible_forks.register import sha,code

ID='sketch5-v6-tactical-sampler-32-2026-11-21-v1'
HERE=Path('benchmarks/v6_tactical_sampler')
OLD='sketch5-v6-invisible-forks-32-2026-11-21-v1'
def read(p):return json.loads(Path(p).read_text())

def roster():
    previous=read(f'benchmarks/plans/{OLD}.json')
    parent=read(previous['parentPlan'])
    old=read(previous['roster'])+read(parent['manifest'])['games']+read('results/local-v6-temporal-belief-panel-2026-11-21-v1.json')
    seen_family={g['family'] for g in old}; seen_seed=set()
    for g in old:seen_seed.update(g.get('seeds',g.get('botSeeds',[])));seen_seed.add(g.get('seed'))
    sources=('rc1-black-repertoire','rc1-exact-escape','rc1-fused-solver','rc1-paired-hidden-replies',
        'rc1-board-mass','rc1-exchange-value','obscuro-roots-carry','obscuro-retention',
        'v5-deadline-only','v6-misty-transfers','v6-belief-parallel-playing','v6-packed-reserve-games',
        'v6-survival-replication','v6-opening-population','v6-primary-phase','v6-private-filter-matches',
        'rc1-historical-population','rc1-historical-replication','rc1-reply-weighted-search','obscuro-overflow-paper-50',
        'v5-hard-deadline-reserve','v6-phase-clock-matrix','v6-terminal-opening-search','v6-opening-posterior')
    rows=[]
    for source in sources:
        for path in sorted(Path('results').glob(f'sketch5-{source}-*/match/*/replay.json.gz')):
            spec=read(path.with_name('spec.json'))
            ids={spec[k] for k in ('seed','blackSeed','whiteSeed') if k in spec}
            if not ids or ids&seen_seed or spec.get('color') not in ('white','black'):continue
            raw=path.read_bytes()
            frames=json.loads(gzip.decompress(raw))['frames']
            if len(frames)<14:continue
            family=code(' '.join(f['move'] for f in frames[1:9]))
            if family in seen_family:continue
            rows.append(dict(path=str(path),sha256=sha(path),side=spec['color'],seed=spec['seed'],botSeeds=sorted(ids),
                        family=family,opponent=spec.get('opponent',source),cohort=source))
    picked=[]; counts=Counter()
    for i in range(96):
        eligible=[r for r in rows if r['side']==('white' if i%2==0 else 'black') and r['family'] not in seen_family and not (set(r['botSeeds'])&seen_seed)]
        if not eligible:continue
        r=min(eligible,key=lambda g:(counts[g['opponent']],code('tactical32v1 '+g['path'])))
        picked.append(r);seen_seed.update(r['botSeeds']);seen_family.add(r['family']);counts[r['opponent']]+=1
        if len(picked)==56:break
    assert len(picked)==56
    return picked

def main():
    old=read(f'benchmarks/plans/{OLD}.json')
    games=roster()
    manifest=Path('results/local-v6-tactical-sampler-roster-2026-11-21-v1.json')
    manifest.write_text(json.dumps(games,indent=1)+'\n')
    hashes=dict(old['hashes'])
    for p in [manifest,*HERE.glob('*.py'),*HERE.glob('*.hpp'),*HERE.glob('*.cpp')]:hashes[str(p)]=sha(p)
    plan=dict(id=ID,output='results/'+ID,roster=str(manifest),source=old['source'],baseline=old['baseline'],hashes=hashes,
              windows=old['windows'],rootDraws=16,workers=8,seats='Both private perspectives of 56 games in 56 unseen opening and seed families; cluster both seats by physical game.',
              comparator='Same frozen two-seed sim-belief ensemble. Same private histories, candidate samples of up to 512, same Gumbels and probability-weighted draw of 32 distinct compatible roots as previous parent-model control.',
              treatment='Start with the control draw. Exchange at most four redundant roots. Preserve every baseline king square and exact (own move, immediate reply) signature. Maximize sum of posterior masses of newly covered reply signatures. Across the whole draw add at most one previously unflagged own move, only when its posterior capture risk is at least 5%; subtract 0.03 from gain for that extra move. Choose the lowest-mass removable donor. No truth inputs.',
              primary='Invisible opponent move panel from new game/seed/first-eight-ply families. Game-balanced exact reply recall on threat-positive turns, false-alert fraction on true safe legal moves, hidden king coverage. Bootstrap paired differences over opening families, 4,000 resamples. Representative phase panel secondary; empty pool scores zero.',
              gate='At least 20 independent threat-positive families. Lower paired 95% bound on exact-reply recall gain >0, upper paired 95% bound on false-alert increase <=0.01 absolute (one percentage point), no reduction in hidden king coverage or loss of any baseline coverage by construction. No retuning on the panel.',
              games=dict(opponent='submitted Fogitos v6 deadline+reserve, unmodified',arms=['matched model 32','same model tactical 32'],
                  weighting='For fresh roots on both arms, assign candidate posterior mass to closest selected exact reply signatures among roots with matching enemy king square when represented, then minimize symmetric difference. Split ties proportional to the selected boards posterior. Scale to mean fresh-root mass one. Keep carried nodes intact.',
                  control='Identical learned model, carry rules and fresh-root budget on both arms. Each plays frozen v6. Preserve probability mass of tactical groups in search. Charge live inference and sampling to the clock.',
                  safety='2 paired seeds per arm at 15+1. Zero forfeits both sides; a sampler activation at normal clock required before interpreting performance.',
                  safetySeed=2251370001,firstSeed=2251380001,pairs=12,clock=[180,2],rule='24 per arm, matched colors and seeds. Report all outcomes including forfeits. Candidate qualifies for further confirmation at 15/24 with zero forfeits and a positive paired difference against the control. No automatic submission.'))
    Path('benchmarks/plans',ID+'.json').write_text(json.dumps(plan,indent=2)+'\n')
    print(len(games),Counter(g['opponent'] for g in games))
if __name__=='__main__':main()
