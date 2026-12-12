"""Run the timed playing screen after the independently repaired forecast panel."""
import json
from pathlib import Path
import sys
import time

from benchmarks.v7_committed_defender import screen
from benchmarks.v7_target_structure.target_archive_repair import paths


def main():
    parent, parent_out=paths('commitment')
    plan=screen.PLAN.with_name(screen.PLAN.name.replace('-v1.json','-v2.json'))
    out=screen.OUT.with_name(plan.stem)
    cfg=json.loads(parent.read_bytes())
    if sys.argv[1:]==['register']:
        previous=json.loads(screen.PLAN.read_bytes())
        excluded={c['family'] for c in cfg['cases']} | {' '.join(line[:2]) for line in previous['openings']}
        scripts=[]
        for n in range(3566500001,3566500051):
            for line in screen.fresh_openings(n):
                key=' '.join(line[:2])
                if key in excluded:continue
                excluded.add(key)
                scripts.append(line)
                if len(scripts)==6:break
            if len(scripts)==6:break
        assert len(scripts)==6
        files=(parent,screen.PLAN,Path(screen.__file__).resolve(),Path(__file__).resolve())
        pins=cfg['pins'] | previous['pins'] | {str(f.relative_to(screen.study.ROOT)):screen.study.digest(f) for f in files}
        screen.study.write(plan,previous | dict(id=plan.stem,parent=parent.stem,pins=pins,
            seeds=[3566700001+2048*i for i in range(12)],orderSeed=3566800001,bootstrap=3566801001,
            openings=[o for script in scripts for o in ([],script)]))
        return
    if sys.argv[1:]!=['wait']:raise SystemExit('use register or wait')
    while not (parent_out/'result.json').exists():
        if (parent_out/'failure.json').exists():raise SystemExit('forecast failure requires review')
        time.sleep(15)
    screen.study.OUT,screen.study.PLAN=parent_out,parent
    screen.OUT,screen.PLAN=out,plan
    with screen.study.compute_slot(plan.stem):screen.run()


if __name__=='__main__':main()
