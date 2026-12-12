"""Build and verify RC2 through the exact frozen RC1 packager and arena harness."""
import hashlib
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.checkpoint_rollouts import build as rc1
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.compute_slot import compute_slot

CONFIG=ROOT/"benchmarks/plans/paired-rollout-checkpoint-rc2.json"
OUTPUT=ROOT/"dist/fogitos-paired-rollouts-rc2.zip"
HOOK=Path(__file__).with_name("safety_floor.py")
NAME="Fogitos Paired Rollouts RC2"


def build(path):
    import copy
    import json
    import os
    import tempfile
    import zipfile
    expected="5acde263eba750f22e9cb4dbac47880396c70dc4f3556e8bc0e68d414a73fa31"
    assert sha(rc1.OUTPUT)==expected
    path.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        target=Path(tmp)/"rc2.zip"
        with zipfile.ZipFile(rc1.OUTPUT) as source, zipfile.ZipFile(target,"w") as out:
            launch=rc1.replace_once(source.read("launch.py"), b"Fogitos Paired Rollouts RC1", NAME.encode())
            launch=rc1.replace_once(launch,b"    rollout_choice.install(ROOT, seed)",
                b"    from safety_floor import clean_challenger\n"
                b"    rollout_choice.challenger = clean_challenger(rollout_choice.challenger)\n"
                b"    rollout_choice.install(ROOT, seed)")
            updates={"safety_floor.py":HOOK.read_bytes(),"launch.py":launch,"rollout-config.json":CONFIG.read_bytes()}
            manifest=json.loads(source.read("package-manifest.json"))
            manifest.update(candidate=NAME,baseArchiveSha256=expected)
            for n,v in updates.items():
                manifest["files"][n]=dict(sha256=hashlib.sha256(v).hexdigest(),bytes=len(v))
            updates["package-manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
            infos=sorted(source.infolist(),key=lambda i:i.header_offset)
            ends=[i.header_offset for i in infos[1:]]+[source.start_dir]
            for entry,end in zip(infos,ends):
                if entry.filename in updates:continue
                source.fp.seek(entry.header_offset)
                info=copy.copy(entry); info.header_offset=out.fp.tell()
                out.fp.write(source.fp.read(end-entry.header_offset))
                out.filelist.append(info);out.NameToInfo[info.filename]=info
            out.start_dir=out.fp.tell()
            for n,v in sorted(updates.items()):
                entry=zipfile.ZipInfo(n,(2026,11,14,0,0,0))
                entry.create_system=3;entry.external_attr=0o100644 << 16
                out.writestr(entry,v)
        with zipfile.ZipFile(target) as archive:
            assert archive.testzip() is None and len(archive.namelist())==len(set(archive.namelist()))==len(manifest["files"])+1
            assert target.stat().st_size<128*1024**2
            for n,v in manifest["files"].items():assert hashlib.sha256(archive.read(n)).hexdigest()==v["sha256"]
        if path.exists():assert sha(path)==sha(target)
        else:os.link(target,path)
    print(json.dumps(dict(archive=str(path),sha256=sha(path),bytes=path.stat().st_size)),flush=True)


def qualify():
    import json
    from benchmarks.checkpoint_rollouts.safety_floor import clean_challenger
    from benchmarks.checkpoint_rollouts.controller import challenger as original
    challenger=clean_challenger(original)
    cfg=read(CONFIG);out=ROOT/"results/sketch5-paired-rollouts-2026-11-14-rc1"
    assert read(out/"gate.json")["effects"]["switches"]>0
    turns=kept=blocked=0;trigger=False
    for path in sorted(out.glob("population-*/game/candidate.jsonl")):
        for line in path.read_text().splitlines():
            row=json.loads(line);t=row.get("rolloutChoice")
            if not t: continue
            proposed=dict(row,move=t["original"]);a=original(proposed,cfg);b=challenger(proposed,cfg)
            assert t["alternative"]==a
            assert b==(a if a and row["kingGuard"]["counts"][a][1]==0 else None)
            turns+=1
            if t["applied"]:
                kept+=b is not None; blocked+=b is None
                if path.parent.parent.name=="population-auxiliary-114150104-white" and row["ply"]==88:
                    assert (t["original"],a,b)==("g2g3","h1h2",None);trigger=True
    assert kept and blocked and trigger
    info=dict(passed=True,checkedTraces=turns,originalSwitchesKept=kept,positiveRiskSwitchesBlocked=blocked,
              identifiedExposureBlocked=trigger,archiveSha256=sha(OUTPUT))
    save(ROOT/"results/local-paired-rollouts-rc2-qualification.json",info)
    print(json.dumps(info))


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--qualify",action="store_true")
    args=parser.parse_args()
    with compute_slot("RC2 historical qualification" if args.qualify else "build paired rollouts RC2"):
        if args.qualify:qualify()
        else:build(OUTPUT)

