"""Pin the conditional, timed test to the original decision rule and fixed weights."""
from pathlib import Path
import json
from benchmarks.v6_invisible_forks.register import sha
from benchmarks.v6_tactical_sampler.register import ID,HERE,read


def main():
    pp=Path('benchmarks/plans',ID+'.json');prior=read(pp)
    depfile=Path('benchmarks/plans/sketch5-v6-learned-root-prior-2026-11-21-v1.json')
    deps=read(depfile)
    pins={**deps['hashes'],**prior['hashes'],str(pp):sha(pp),str(depfile):sha(depfile)}
    release='dist/fogitos-deadline-reserve-rc1.zip'
    pins[release]=sha(release)
    for name in ('cpu_model.py','server.py','build.py','live.inc','export.py','games.py','games_register.py'):
        path=HERE/name;pins[str(path)]=sha(path)
    # .inc is a normal pinned native source, same extension used by the earlier weighting module.
    spec=prior['games'];gid=ID.replace('-32-','-games-')
    p=dict(id=gid,output='results/'+gid,diagnostic=prior['output'],baseline=prior['baseline'],release=release,
       hashes=pins,remoteHashes=deps['remoteHashes'],base=prior['source'],reserveBrain=deps['reserveBrain'],
       stockfish=deps['stockfish'],modelPython=deps['modelPython'],resources=dict(deps['resources'],maximumWorkers=24),
       clock=spec['clock'],safetyClock=[15,1],arms=['current','tactical'],pairs=spec['pairs'],
       firstSeed=spec['firstSeed'],safetySeed=spec['safetySeed'],seedOffset=1000000,
       privateInference='CPU through persistent scorer; two frozen networks CPU-checked against Torch. Report exact swaps, scored proposals, expired attempts and score fallbacks. No retuning.',
       decisionRule=spec)
    Path('benchmarks/plans',gid+'.json').write_text(json.dumps(p,indent=2)+'\n')
if __name__=='__main__':main()
