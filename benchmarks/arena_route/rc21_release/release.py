"""Build the arena RC21 artifact directly from the frozen RC12c Linux archive."""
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


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def edit(text, anchor, replacement):
    if text.count(anchor) != 1:
        raise ValueError(("Unknown frozen source", anchor))
    return text.replace(anchor, replacement)


def build(here, root, plan, host, available):
    slots = []
    while not slots:
        slots = available(1, [])
        if not slots:
            time.sleep(12)
    lane, handles = slots[0]
    original = os.sched_getaffinity(0)
    try:
        os.sched_setaffinity(0, lane)
        return build_pinned(here, root, plan, host, lane)
    finally:
        os.sched_setaffinity(0, original)
        for handle in handles:
            handle.close()


def build_pinned(here, root, plan, host, lane):
    source = root / "release" / plan["base"]
    target = here / plan["candidate"]
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    adapter = here / "rc21_candidate"
    load(adapter / "install.py", "rc21_mechanism").install(target)
    native = target / "native"
    sources = {p.name: digest(p) for p in sorted(native.iterdir()) if p.is_file()}
    with ZipFile(source.with_suffix(".zip")) as archive:
        old = {i.filename for i in archive.infolist() if not i.is_dir()}
        changed = {n for n in old if (target / n).read_bytes() != archive.read(n)}
    if changed != {"native/search.hpp", "native/brain.cpp"}:
        raise ValueError(("Unexpected native installation", changed))
    extra = {str(p.relative_to(target)) for p in native.iterdir() if p.is_file()} - old
    if any(not n.endswith((".inc", ".hpp")) for n in extra):
        raise ValueError(("Unrecognized native support files", extra))
    launch = target / "launch.py"
    text = edit(launch.read_text(), "DEFAULTS = {", 'DEFAULTS = {\n    "FOW_RC21_MODE": "paired",')
    if text.count("v11-rc12c") != 2:
        raise ValueError("Unknown stock checkpoint identity")
    launch.write_text(text.replace("v11-rc12c", target.name))
    if host.defaults(target) != (host.defaults(source) | {plan["flag"]: "paired"}):
        raise ValueError("Unknown RC21 production settings")
    readme = target / "README.md"
    readme.write_text("# Fogitos v11 RC21\n\n"
                      "This checkpoint compares a shared opponent reply between two moves in the same "
                      "modeled private situation. The launcher enables paired expansion on ordinary search "
                      "turns. Set FOW_RC21_MODE=off for the stock RC12c search.\n\n" + readme.read_text())
    compile_args = ["prlimit", "--as=8589934592", "--", "c++", "-O3", "-std=c++17", "-pthread", "-I", native]
    subprocess.run([*compile_args, native / "brain.cpp", "-o", target / "bin/brain"], check=True)
    subprocess.run([*compile_args, adapter / "fixture.cpp", "-o", here / "fixture"], check=True)
    subprocess.run([here / "fixture"], check=True)
    prior = root / "runs/rc13-castling-leaf-repair-20261130-v1"
    parity_path = here / "parity.py"
    frozen_script = (prior / "parity.py").read_text()
    parity_path.write_text(edit(frozen_script, "rows = {}", 'os.environ["FOW_RC21_MODE"]="off"\nrows = {}'))

    def replay(pkg):
        return json.loads(subprocess.check_output([host.PY, "-B", parity_path, pkg, prior / "parity"]))

    reference = replay(source)
    if replay(target) != reference:
        raise ValueError("The disabled candidate changed stock fixed-work actions, weights or work")
    host.write(here / "mechanism.json", dict(nativeFixture=True, flagOff=reference, sources=sources))
    pack_dir = root / "runs/rc18-quiet-frontier-20261202-v1"
    sys.path.insert(0, str(pack_dir))
    try:
        pack = load(pack_dir / "build.py", "rc18_packer").pack
    finally:
        sys.path.remove(str(pack_dir))
    archive = pack(target, sorted(old | extra))
    sha = digest(archive)
    host.verify(target, sha)
    checker = here / "checker.py"
    checker.write_text(edit((root / "src/zip_check.py").read_text(),
                            "os.sched_setaffinity(0,{60,188,61,189})", "assert len(os.sched_getaffinity(0))==4"))
    log = here / "checker.log"
    with log.open("x") as output:
        subprocess.run(["prlimit", "--as=8589934592", "--", host.PY, "-Bu", checker, archive],
                       cwd=here, stdout=output, stderr=subprocess.STDOUT, check=True, timeout=2700)
    lines = log.read_text().splitlines()
    games = [line for line in lines if line.startswith("candidate as ")]
    if len(games) != 2 or not all("failed side None" in line for line in games) or "build.sh exit 0 | files not OK: 0" not in lines:
        raise ValueError(("Archive verification", games))
    receipt = dict(archive=archive.name, sha256=sha, brain=digest(target / "bin/brain"), parent=plan["baseSHA256"],
                   games=games, fixture=True, fixedWorkParity=reference, lane=lane, nativeBeforeLab=sources,
                   installerSHA256=digest(adapter/"install.py"), normalSettings=host.defaults(target))
    host.write(here / "qualified.json", receipt)
    return receipt

