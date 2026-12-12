"""Build the exact RC23 production package on a leased Sketch5 lane."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent
ROOT = RUNS.parent
P = json.loads((HERE/"protocol.json").read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qualify(host, helpers, lane):
    source = ROOT/"release"/P["base"]
    target = HERE/P["candidate"]
    shutil.copytree(source,target,ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    adapter = HERE/"rc23_candidate"
    helpers.load(adapter/"install.py","rc23_native_installer").install(target)
    native = target/"native"
    sources = {f.name:digest(f) for f in sorted(native.iterdir()) if f.is_file()}
    with ZipFile(source.with_suffix(".zip")) as stock:
        old = {f.filename for f in stock.infolist() if not f.is_dir()}
        changed = {name for name in old if (target/name).read_bytes()!=stock.read(name)}
    if changed!={"native/search.hpp","native/brain.cpp"}:
        raise ValueError(("Unexpected frozen source changes", changed))
    extra = {str(f.relative_to(target)) for f in native.iterdir() if f.is_file()}-old
    if any(not f.endswith((".hpp",".inc")) for f in extra):
        raise ValueError(("Unrecognized installed source", extra))
    launch = target/"launch.py"
    setting = f'    "{P["flag"]}": "{P["defaultValue"]}",'
    text = helpers.edit(launch.read_text(), "DEFAULTS = {", "DEFAULTS = {\n"+setting)
    if text.count(P["base"])!=2:
        raise ValueError("Unrecognized parent launcher")
    launch.write_text(text.replace(P["base"],P["candidate"]))
    if host.defaults(target)!=(host.defaults(source)|{P["flag"]:P["defaultValue"]}):
        raise ValueError("Unexpected default setting outside RC23")
    readme = target/"README.md"
    readme.write_text("# Fogitos v11 RC23\n\n"+P["change"]+"\n\nThe arena launcher enables FOW_RC23_MODE=paired. Set the environment to off to recover the stock RC12c decision path.\n\n"+readme.read_text())
    cmd = ["prlimit","--as=8589934592","--","c++","-O3","-std=c++17","-pthread","-I",native]
    subprocess.run([*cmd,native/"brain.cpp","-o",target/"bin/brain"],check=True)
    subprocess.run([*cmd,adapter/"fixture.cpp","-o",HERE/"fixture"],check=True)
    fixture = subprocess.check_output([HERE/"fixture"],text=True)
    prior = RUNS/"rc13-castling-leaf-repair-20261130-v1"
    script=HERE/"parity.py"
    script.write_text(helpers.edit((prior/"parity.py").read_text(),"rows = {}",f"os.environ[{P['flag']!r}]='off'\nrows = {{}}"))

    def replay(pkg):
        return json.loads(subprocess.check_output([host.PY,"-B",script,pkg,prior/"parity"]))

    stock_parity = replay(source)
    if stock_parity!=replay(target) or set(stock_parity)!={"white","black"} or any(len(v)!=3 for v in stock_parity.values()):
        raise ValueError("Disabled RC23 differs from stock fixed-work decisions")
    host.write(HERE/"mechanism.json",dict(nativeFixture=fixture,flagOff=stock_parity,nativeBeforeLab=sources))
    pack_dir=RUNS/"rc18-quiet-frontier-20261202-v1"
    sys.path.insert(0,str(pack_dir))
    try:
        archive=helpers.load(pack_dir/"build.py","frozen_release_tools").pack(target,sorted(old|extra))
    finally:
        sys.path.remove(str(pack_dir))
    sha=digest(archive)
    host.verify(target,sha)
    checker=HERE/"checker.py"
    checker.write_text(helpers.edit((ROOT/"src/zip_check.py").read_text(),"os.sched_setaffinity(0,{60,188,61,189})",
                                    "assert len(os.sched_getaffinity(0))==4"))
    with (HERE/"checker.log").open("x") as output:
        subprocess.run(["prlimit","--as=8589934592","--",host.PY,"-Bu",checker,archive],cwd=HERE,
                       stdout=output,stderr=subprocess.STDOUT,check=True,timeout=2700)
    lines=(HERE/"checker.log").read_text().splitlines()
    games=[line for line in lines if line.startswith("candidate as ")]
    if (len(games)!=2 or {line.split()[2] for line in games}!={"white","black"} or
            not all("failed side None" in line for line in games) or "build.sh exit 0 | files not OK: 0" not in lines):
        raise ValueError(("Linux ZIP check failed",games))
    return dict(archive=archive.name,sha256=sha,brain=digest(target/"bin/brain"),parent=P["baseSHA256"],games=games,
                nativeFixture=fixture,flagOff=stock_parity,lane=lane,nativeBeforeLab=sources,
                installerSHA256=digest(adapter/"install.py"),normalSettings=host.defaults(target),strengthGames=0)


def main():
    with (HERE/"started.json").open("x") as f:
        json.dump(dict(pid=os.getpid(),time=time.time()),f)
    if HERE.name!=P["id"] or any(k.startswith("FOW_") for k in os.environ):
        raise ValueError("Unexpected study identity or player setting")
    subprocess.run(["sha256sum","--quiet","-c","sources.sha256"],cwd=HERE,check=True)
    for rel,sha in P["dependencySHA256"].items():
        if digest(ROOT/rel)!=sha:
            raise ValueError(("Changed dependency",rel))
    prior=RUNS/P["prior"]
    if digest(prior/"closed.jsonl")!=P["priorLedgerSHA256"] or json.loads((prior/"decision.json").read_text())["passed"] is not False:
        raise ValueError("Unexpected RC22 predecessor decision")
    sys.path.insert(0,str(RUNS/"rc12c-overnight-belief-20261201-v1"))
    import overnight as legacy
    sys.path.insert(0,str(RUNS/"rc21-paired-expansion-field-20261202-v1"))
    import release as helpers
    host=legacy.host
    for name,sha in {P["base"]:P["baseSHA256"],**P["opponentHashes"]}.items():
        host.verify(ROOT/"release"/name,sha)
    host.write(HERE/"progress.json",dict(stage="waiting for one build lane"))
    slots = []
    while not slots:
        slots=legacy.available(1,[])
        if not slots:
            time.sleep(12)
    lane,handles=slots[0]
    affinity=os.sched_getaffinity(0)
    try:
        os.sched_setaffinity(0,lane)
        host.write(HERE/"progress.json",dict(stage="native fixture, parity and arena ZIP checks",lanes=[lane]))
        receipt=qualify(host,helpers,lane)
    finally:
        os.sched_setaffinity(0,affinity)
        for h in handles:
            h.close()
    host.write(HERE/"qualified.json",receipt)
    host.write(HERE/"progress.json",dict(stage="complete",packageQualified=True,strengthGames=0,lanes=[]))


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        with (HERE/"error.json").open("x") as out:
            json.dump(dict(error=repr(exc),at=time.time()),out)
        raise

