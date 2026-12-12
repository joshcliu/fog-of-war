"""Qualify one patched Linux package with stock behavior by default."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from zipfile import ZipFile


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def qualify(here, root, plan, host, acquire):
    slots = []
    while not slots:
        slots = acquire(1, [])
        if not slots:
            time.sleep(15)
    lane, locks = slots[0]
    affinity = os.sched_getaffinity(0)
    try:
        os.sched_setaffinity(0,lane)
        return build(here, root, plan, host, lane)
    finally:
        os.sched_setaffinity(0, affinity)
        for lock in locks:
            lock.close()


def build(here, root, plan, host, lane):
    parent = root / "release" / plan["base"]
    target = here / plan["candidate"]
    adapter = here / "v11_posterior_roots"
    target.mkdir()
    with ZipFile(parent.with_suffix(".zip")) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            dst = target/info.filename
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(parent/info.filename, dst)
    limit = ["prlimit","--as=8589934592","--"]
    subprocess.run([*limit,host.PY,"-B",adapter/"install.py",target],check=True)
    with ZipFile(parent.with_suffix(".zip")) as archive:
        names = {info.filename for info in archive.infolist() if not info.is_dir()}
        changed = {name for name in names if (target/name).read_bytes() != archive.read(name)}
    added = {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()} - names
    if changed != {"native/search.hpp","native/brain.cpp"} or added != {"native/posterior_roots.inc"}:
        raise ValueError(("Unexpected native diff",sorted(changed), sorted(added)))
    launch = target/"launch.py"
    original = launch.read_text()
    if original.count("DEFAULTS = {") != 1 or original.count("v11-rc12c") != 2:
        raise ValueError("Unexpected frozen launcher")
    launch.write_text(original.replace("v11-rc12c",target.name).replace(
        "DEFAULTS = {", 'DEFAULTS = {\n    "FOW_POSTERIOR_ROOTS": "off",'))
    if host.defaults(target) != host.defaults(parent) | {"FOW_POSTERIOR_ROOTS":"off"}:
        raise ValueError("Other base settings changed")
    flags = [*limit,"c++","-O3","-std=c++17","-pthread","-I",target/"native"]
    for src, out in ((target/"native/brain.cpp", target/"bin/brain"),(adapter/"fixture.cpp",here/"fixture")):
        subprocess.run([*flags,src,"-o",out],check=True)
    with (here/"fixture.log").open("x") as output:
        subprocess.run([*limit,here/"fixture"],stdout=output,stderr=subprocess.STDOUT,check=True)
    prior = root/"runs/rc13-castling-leaf-repair-20261130-v1"
    parity_source = (prior/"parity.py").read_text()
    def replace_once(text, needle, replacement):
        if text.count(needle)!=1:
            raise ValueError(("Unknown frozen parity driver",needle))
        return text.replace(needle,replacement)
    def replay(pkg, script):
        return json.loads(subprocess.check_output([*limit,host.PY,"-B",script,pkg,prior/"parity"]))
    # This historical harness sets the package defaults internally; set any experimental
    # mode after that point so the check actually reaches the native path.
    absent = here/"parity-unset.py"
    absent.write_text(replace_once(parity_source,"rows = {}",'os.environ.pop("FOW_POSTERIOR_ROOTS",None)\nrows = {}'))
    reference = replay(parent,prior/"parity.py")
    if replay(target,prior/"parity.py")!=reference or replay(target,absent)!=reference:
        raise ValueError("Flag-off replay differs from reference")
    by_mode = {}
    for mode in ("warm","cold"):
        probe = here/f"parity-{mode}.py"
        text = replace_once(parity_source,"rows = {}",f'os.environ["FOW_POSTERIOR_ROOTS"]={mode!r}\nrows = {{}}')
        keys = "('choice','positions','iterations','expansions','strategy')"
        text = replace_once(text,keys,"('choice','positions','posteriorMode','posteriorSelected','posteriorRosterHash','posteriorReused')")
        probe.write_text(text)
        by_mode[mode] = replay(target,probe)
    # The modes share the complete initial state for each seat. At subsequent
    # decisions the forced player observations match but their internal search can differ.
    same = {}
    for color in ("white","black"):
        same[color]=[]
        for w,c in zip(by_mode["warm"][color],by_mode["cold"][color]):
            if w["posteriorMode"]!="warm" or c["posteriorMode"]!="cold" or c["posteriorReused"]:
                raise ValueError(("Private replay failed to reach the proper native path",color))
            same[color].append(all(w[k]==c[k] for k in ("positions","posteriorSelected","posteriorRosterHash")))
        if not same[color][0]:
            raise ValueError(("Root draw mismatch from identical first-turn state",color))
    host.write(here/"mechanism.json",dict(nativeFixture=True,fixedWorkParity=reference,lane=lane,
               matchedPrivateReplay=by_mode,samePosteriorRoster=same,
               fixtureSHA256=digest(here/"fixture"),sources={n:digest(target/n) for n in sorted(changed | added)}))
    pack_dir = root/"runs/rc18-quiet-frontier-20261202-v1"
    spec = importlib.util.spec_from_file_location("frozen_roster_pack",pack_dir/"build.py")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0,str(pack_dir))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(pack_dir))
    zip_path = module.pack(target,sorted(names|added))
    sha = digest(zip_path)
    host.verify(target,sha)
    checker = here/"checker.py"
    code = (root/"src/zip_check.py").read_text()
    anchor = "os.sched_setaffinity(0,{60,188,61,189})"
    if code.count(anchor)!=1:
        raise ValueError("Unknown package checker")
    checker.write_text(code.replace(anchor,"assert len(os.sched_getaffinity(0)) == 4"))
    with (here/"checker.log").open("x") as log:
        subprocess.run([*limit,host.PY,"-Bu",checker,zip_path],cwd=here,stdout=log,
                       stderr=subprocess.STDOUT, timeout=2700, check=True)
    lines = (here/"checker.log").read_text().splitlines()
    games = [s for s in lines if s.startswith("candidate as ")]
    if len(games)!=2 or not all("failed side None" in s for s in games) or "build.sh exit 0 | files not OK: 0" not in lines:
        raise ValueError(("Packaged two-seat test",games))
    host.write(here/"qualified.json",dict(archive=zip_path.name,sha256=sha,parent=plan["baseSHA256"],
               worker=digest(target/"bin/brain"),compiler=subprocess.check_output(["c++","--version"],text=True).splitlines()[0],games=games))
    return target, sha
