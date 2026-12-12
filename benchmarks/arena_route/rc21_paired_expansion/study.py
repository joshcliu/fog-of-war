"""Run the sealed RC12c telemetry study under the established arena resource leases."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from zipfile import ZipFile

from audit_score import game_summary, grade, summary
from install import install

HERE=Path(__file__).resolve().parent
RUNS=HERE.parent
ROOT=RUNS.parent
PLAN=json.loads((HERE/"protocol.json").read_text())
FLAG="FOW_RC21_AUDIT"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def unique_edit(s, marker, replacement):
    if s.count(marker)!=1:
        raise ValueError(("Unknown frozen harness",marker))
    return s.replace(marker,replacement)


def qualify(host,available):
    leases=[]
    while not leases:
        leases=available(1,[])
        if not leases: time.sleep(12)
    lane,handles=leases[0]
    affinity=os.sched_getaffinity(0)
    try:
        os.sched_setaffinity(0,lane)
        source=ROOT/"release"/PLAN["base"]
        target=HERE/"instrumented"/PLAN["base"]
        shutil.copytree(source,target,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
        install(target)
        launcher=target/"launch.py"
        launcher.write_text(unique_edit(launcher.read_text(),"DEFAULTS = {","DEFAULTS = {\n    \""+FLAG+"\": \"0\","))
        with ZipFile(source.with_suffix(".zip")) as source_zip:
            names=sorted(i.filename for i in source_zip.infolist() if not i.is_dir())
            changes={n for n in names if (target/n).read_bytes()!=source_zip.read(n)}
        if changes!={"native/brain.cpp","native/search.hpp","launch.py"}:
            raise ValueError(("Unexpected audit source changes",changes))
        # Reuse the release's deterministic packaging and SHA256SUMS format.
        import runpy
        pack=runpy.run_path(str(RUNS/"rc18-quiet-frontier-20261202-v1/build.py"),run_name="rc18_packer")["pack"]
        for src,out in ((target/"native/brain.cpp",target/"bin/brain"), (HERE/"fixture.cpp",HERE/"fixture")):
            subprocess.run(["prlimit","--as=8589934592","--","c++","-O3","-std=c++17","-pthread","-I",target/"native",src,"-o",out],check=True)
        subprocess.run([HERE/"fixture"],check=True)
        archive=pack(target,sorted(set(names)|{"native/paired_audit.inc"}))
        package_sha=digest(archive)
        host.verify(target,package_sha)
        prior=RUNS/"rc13-castling-leaf-repair-20261130-v1"
        src=(prior/"parity.py").read_text()
        src=unique_edit(src,"rows = {}",'os.environ["FOW_RC21_AUDIT"]=sys.argv[3]\nrows = {}')
        src=unique_edit(src,"for x in sys.argv[1:]","for x in sys.argv[1:3]")
        src=unique_edit(src,"turns.append({k:result[k] for k in","if sys.argv[3]=='1' and (not result.get('pairedAudit') or result['pairedAuditMicros']>150000):\n                raise ValueError(('Missing or expensive audit',color,result))\n            turns.append({k:result[k] for k in")
        src=unique_edit(src,"            views = []","            turns[-1]['auditMicros']=result.get('pairedAuditMicros')\n            views = []")
        fixture=HERE/"parity-local.py";fixture.write_text(src)
        def run(pkg,flag):
            return json.loads(subprocess.check_output([str(host.PY),"-B",fixture,pkg,prior/"parity",str(flag)]))
        parity={"frozen":run(source,0),"disabled":run(target,0),"enabled":run(target,1)}
        def comparable(cases):
            return {c:[{k:v for k,v in t.items() if k!="auditMicros"} for t in turns] for c,turns in cases.items()}
        if not comparable(parity["frozen"])==comparable(parity["disabled"])==comparable(parity["enabled"]):
            raise ValueError("Stock action, strategy, work or belief parity failed")
        host.write(HERE/"qualified.json",dict(workerSHA256=digest(target/"bin/brain"),archiveSHA256=package_sha,
                                             sourceSHA256=PLAN["baseSHA256"],fixture=True,parity=parity,buildLane=lane))
        return target,package_sha
    finally:
        os.sched_setaffinity(0,affinity)
        for handle in handles:handle.close()


def main():
    with (HERE/"started.json").open("x") as f:
        json.dump(dict(time=time.time(),pid=os.getpid()),f)
    if HERE.name!=PLAN["id"] or any(k.startswith("FOW_") for k in os.environ):
        raise ValueError("Unexpected job identity or inherited player flags")
    subprocess.run(["sha256sum","--quiet","-c","sources.sha256"],check=True,cwd=HERE)
    for name,expected in PLAN["dependencySHA256"].items():
        if digest(ROOT/name)!=expected:raise ValueError(("Changed dependency",name))
    sys.path.insert(0,str(RUNS/"rc12c-overnight-belief-20261201-v1"))
    import overnight as legacy
    host=legacy.host
    host.HERE=legacy.HERE=HERE
    legacy.P=host.PLAN=PLAN
    host.acquire=legacy.available
    host.seeds=lambda spec,pair,color:(spec["firstSeed"]+pair,spec["firstSeed"]+pair+PLAN["opponentSeedOffset"])
    host.write(HERE/"progress.json",dict(stage="preflight"))
    for rel,expected in host.HARNESS.items():
        if digest(ROOT/"src"/rel)!=expected:raise ValueError(("Changed referee or match runner",rel))
    for name,sha in {PLAN["base"]:PLAN["baseSHA256"],**PLAN["opponentHashes"]}.items():
        host.verify(ROOT/"release"/name,sha)
    host.check_seeds()
    host.write(HERE/"progress.json",dict(stage="qualifying exact stock and instrumented copy"))
    probe,sha=qualify(host,legacy.available)
    host.PACKAGE=legacy.BASE=probe

    def validate(mode,item,specs,lane):
        op,arm,pair,color=item
        row=legacy.validate(mode,item,specs,lane)
        if min(row["candidateClock"],row["opponentClock"])<=0:raise ValueError(("Forfeit or exhausted clock",item))
        folder=host.HERE/mode/op
        stem=f"{arm}-{pair:03}-{color}"
        game=json.loads(gzip.decompress((folder/"games"/(stem+".json.gz")).read_bytes()))
        path=folder/"metrics"/(stem+".candidate.jsonl")
        row["audit"]=game_summary(path,game,color)
        return row

    host.validate=validate
    for op in PLAN["opponentHashes"]:
        d=HERE/"runners"/op;d.mkdir(parents=True)
        s=(ROOT/"src/runner.py").read_text()
        if s.count("else 'v7'")!=2:raise ValueError("Unknown runner seat naming")
        (d/"runner.py").write_text(s.replace("else 'v7'","else "+repr(op)))
        shutil.copy2(ROOT/"src/referee.py",d/"referee.py")
    leases=[]
    try:
        safety=host.play("safety",PLAN["safety"],leases)
        if len(safety)!=2 or any(r["audit"]["nativeTurns"]==0 for r in safety):
            raise ValueError("Two safety seats with audit telemetry required")
        host.write(HERE/"safety.json",summary(safety))
        rows=host.play("field",PLAN["panels"],leases)
    finally:
        for _,handles in leases:
            for f in handles:f.close()
    for name,expected in {PLAN["base"]:PLAN["baseSHA256"],**PLAN["opponentHashes"]}.items():
        host.verify(ROOT/"release"/name,expected)
    host.verify(probe,sha)
    decision=grade(rows,64)
    decision.update(ledgerSHA256=digest(HERE/"field/verified.jsonl"),instrumentedSHA256=sha)
    host.write(HERE/"decision.json",decision)
    host.write(HERE/"progress.json",dict(stage="complete",games=len(rows),passed=decision["passed"]))


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        with (HERE/"error.json").open("x") as f:
            json.dump({"error":repr(exc)},f)
        raise
