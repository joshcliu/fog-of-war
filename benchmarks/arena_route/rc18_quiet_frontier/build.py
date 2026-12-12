"""Qualify the exact native build and Linux ZIP that enter the matches."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from install import install


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def edit_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Unexpected fixture source at {old}")
    return text.replace(old, new)


def pack(target, names):
    sums = (digest(target / n) + "  " + n + "\n" for n in names if n != "SHA256SUMS")
    (target / "SHA256SUMS").write_text("".join(sums))
    archive = target.with_suffix(".zip")
    with ZipFile(archive, "x") as zipped:
        for name in names:
            info = ZipInfo(name, (2026, 12, 2, 0, 0, 0))
            executable = name in {"run.sh", "build.sh", "bin/brain", "bin/stockfish14"}
            info.external_attr = (0o100755 if executable else 0o100644) << 16
            zipped.writestr(info, (target / name).read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=6)
    return archive


def qualify(here, root, plan, host, acquire):
    leases = acquire(1, [])
    while not leases:
        time.sleep(15)
        leases = acquire(1, [])
    lane, handles = leases[0]
    affinity = os.sched_getaffinity(0)
    try:
        os.sched_setaffinity(0, lane)
        parent = root / "release" / plan["base"]
        target = here / plan["candidate"]
        shutil.copytree(parent, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        install(target)
        with ZipFile(parent.with_suffix(".zip")) as archive:
            names = sorted(i.filename for i in archive.infolist() if not i.is_dir())
            changed = {n for n in names if (target / n).read_bytes() != archive.read(n)}
        if changed != {"README.md", "launch.py", "native/search.hpp", "native/brain.cpp"}:
            raise ValueError(("Unexpected package source changes", sorted(changed)))
        for src, out in ((target / "native/brain.cpp", target / "bin/brain"), (here / "fixture.cpp", here / "fixture")):
            subprocess.run(["prlimit", "--as=8589934592", "--", "c++", "-O3", "-std=c++17", "-pthread",
                            "-I", target / "native", src, "-o", out], check=True)
        subprocess.run([here / "fixture"], check=True)
        prior = root / "runs/rc13-castling-leaf-repair-20261130-v1"
        source = (prior / "parity.py").read_text()
        script = here / "parity-off.py"
        script.write_text(edit_once(source, "rows = {}", f"os.environ[{plan['flag']!r}]='0'\nrows = {{}}"))
        def replay(pkg):
            return json.loads(subprocess.check_output([host.PY, "-B", script, pkg, prior / "parity"]))
        verified = replay(target)
        if verified != replay(parent):
            raise ValueError("Disabled frontier changed a stock fixed-work decision")
        host.write(here / "mechanism.json", dict(nativeFixture=True, flagOff=verified))
        archive = pack(target, names)
        sha = digest(archive)
        host.verify(target, sha)
        checker = here / "checker.py"
        checker.write_text(edit_once((root / "src/zip_check.py").read_text(),
            "os.sched_setaffinity(0,{60,188,61,189})", "assert len(os.sched_getaffinity(0))==4"))
        log = here / "checker.log"
        with log.open("x") as output:
            subprocess.run(["prlimit", "--as=8589934592", "--", host.PY, "-Bu", checker, archive],
                           cwd=here, stdout=output, stderr=subprocess.STDOUT, timeout=2700, check=True)
        lines = log.read_text().splitlines()
        games = [s for s in lines if s.startswith("candidate as ")]
        if len(games) != 2 or not all("failed side None" in s for s in games) or "build.sh exit 0 | files not OK: 0" not in lines:
            raise ValueError(("ZIP check", games))
        host.write(here / "qualified.json", dict(archive=archive.name, sha256=sha, parent=plan["baseSHA256"],
                                                  worker=digest(target / "bin/brain"), games=games))
        return target, sha
    finally:
        os.sched_setaffinity(0, affinity)
        for handle in handles:
            handle.close()
