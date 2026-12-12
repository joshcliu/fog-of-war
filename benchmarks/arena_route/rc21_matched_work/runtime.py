"""Build copy-on-write lab packages and start ordinary frozen private seats on Sketch5."""
import importlib.util
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import zipfile
from types import SimpleNamespace
from unittest.mock import patch

from comparison import admission, sha256

HERE = Path(__file__).resolve().parent
BASE = Path("/mnt/md0/jcliu/fow-arena-route")
MAIN = Path("/mnt/md0/jcliu/fog-of-war")
TARGET, OPPONENT = "v11-rc12c", "v10-rc19"
ZIP_HASH = {
    TARGET: "e52e9c333c926f580224cb5f3aeebc6c40a16fb3120261575af5eca85b5497ad",
    OPPONENT: "66d5a0bff1896b72e1ae133add16dc5d975c4fcb5f8194386beae478d0fdf9d9",
}
LEGACY = BASE / "runs/rc13-clock-risk-live-forks-20261130-v1/legacy"


def load_fork(build_dir):
    for path, expected in (
        (LEGACY / "fork_lab.py", "ebed1adbce0e09173bbc38825144ae921d744511bbe073d8ddf41f34e60f2487"),
        (MAIN / "benchmarks/v6_live_forks/controller.py", "94419385acce326c232f0f91b189348133836e4baefd50056930384c57026564"),
        (MAIN / "benchmarks/v6_live_forks/family.py", "fc6a2d95be5974985a0212e44b68cc2d87379651b6f8e094edbc91e16d5703cf"),
        (MAIN / "benchmarks/v6_live_forks/snapshot.hpp", "f3504df4611e7ffc28fcc784fa5e6c0af39ea07aa503d0d3daa72404c355dd11"),
    ):
        if sha256(path) != expected:
            raise ValueError(("Changed fork dependency", path))
    sys.path.insert(0, str(LEGACY))
    import fork_lab
    fork_lab.HERE = fork_lab.ARENA = Path(build_dir).resolve()
    return fork_lab


def build_lab(args):
    gate = admission(args.audit)
    if sha256(args.work_installer) != args.installer_sha:
        raise ValueError("Native adapter fingerprint differs from approved design")
    if not 0 < args.menus or not 0 < args.updates:
        raise ValueError("Positive published-work targets required")
    directory = Path(args.build).resolve()
    directory.mkdir(exist_ok=False)
    fork = load_fork(directory)
    # This installer adds the isolated LABWORK implementation only after the
    # opportunity gate. The exact files it produces are sealed in the manifest.
    spec = importlib.util.spec_from_file_location("isolated_rc21_work", args.work_installer)
    installer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(installer)
    report = dict(gate=gate, installer=args.installer_sha, menus=args.menus, updates=args.updates,
                  seedHook=sha256(HERE / "seeds.inc"), packages={})
    for name, expected in ZIP_HASH.items():
        source = BASE / "release" / name
        archive = source.with_suffix(".zip")
        if sha256(archive) != expected:
            raise ValueError(("Wrong frozen release", archive))
        dest = directory / "release" / name
        shutil.copytree(source, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        with zipfile.ZipFile(archive) as z:
            for item in z.infolist():
                if not item.is_dir() and (dest / item.filename).read_bytes() != z.read(item):
                    raise ValueError(("Release differs from archive", name, item.filename))
        if name == TARGET:
            installer.install(dest)  # includes the stock read-only eligibility audit
        production_native = {p.name: sha256(p) for p in sorted((dest / "native").iterdir()) if p.is_file()}
        brain = dest / "native/brain.cpp"
        hook = (HERE / "seeds.inc").read_text()
        brain.write_text(fork.controller.replace(brain.read_text(), "            size_t seq,count;",
                                                 hook + "\n            size_t seq,count;"))
        package = fork.build(name)
        if name == TARGET:
            fixture_cpp = Path(args.work_installer).resolve().parent / "fixture.cpp"
            fixture_binary = directory / "native-fixture"
            subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", "-I", package / "native",
                            fixture_cpp, "-o", fixture_binary], check=True)
            subprocess.run([fixture_binary], check=True)
            report["nativeFixture"] = dict(source=sha256(fixture_cpp), binary=sha256(fixture_binary), passed=True)
        parity = BASE / "runs/rc13-castling-leaf-repair-20261130-v1"
        parity_script = parity / "parity.py"
        if sha256(parity_script) != "086b1e6a7b243825a38fd19b798fa6d56e8537086ffff8e3f8f9860d5ce4ec9b":
            raise ValueError("Changed frozen fixed-work parity harness")
        parity_rows = []
        for candidate in (source, package):
            fixture = subprocess.check_output([sys.executable, "-B", parity_script, candidate, parity / "parity"],
                                               env={k: v for k, v in os.environ.items() if not k.startswith("FOW_")})
            parity_rows.append(json.loads(fixture))
        if parity_rows[0] != parity_rows[1]:
            raise ValueError(("Frozen release and COW package disagree", name))
        report["packages"][name] = dict(archive=expected, brain=sha256(package / "bin/brain"),
            nativeBeforeLab=production_native,
            fixedWorkParity=parity_rows[0],
            source={p.name: sha256(p) for p in sorted((package / "native").iterdir()) if p.is_file()})
    fork.save(directory / "build.json", report)


def adopt_build(directory, old, installer_sha, gate):
    """Use the already-qualified v2 Linux binaries, after verifying their complete field resources."""
    source=old / "lab-build"
    report=json.loads((source/"build.json").read_text())
    if (report["gate"]!=gate or report["installer"]!=installer_sha
            or report["seedHook"]!=sha256(HERE/"seeds.inc") or not report["nativeFixture"]["passed"]):
        raise ValueError("Predecessor package, audit, seed hook, or native fixture changed")
    for name,expected in ZIP_HASH.items():
        pkg=source/"packages"/name
        row=report["packages"][name]
        archive=BASE/"release"/(name+".zip")
        native={p.name:sha256(p) for p in (pkg/"native").iterdir() if p.is_file()}
        if (sha256(archive)!=expected or row["archive"]!=expected or sha256(pkg/"bin/brain")!=row["brain"]
                or native!=row["source"] or not row["fixedWorkParity"]):
            raise ValueError(("Predecessor build integrity failure",name))
        with zipfile.ZipFile(archive) as z:
            for f in z.infolist():
                if not f.is_dir() and not f.filename.startswith("native/") and f.filename!="bin/brain":
                    if (pkg/f.filename).read_bytes()!=z.read(f):
                        raise ValueError(("Non-native resource changed",name,f.filename))
    directory.mkdir()
    (directory/"packages").symlink_to(source/"packages", target_is_directory=True)
    shutil.copyfile(source/"build.json",directory/"build.json")


def make_seat(fork, directory, name, color, seed, rounds, scope, fixture_settings=None):
    pkg = directory / "packages" / name
    env = runpy.run_path(str(pkg / "launch.py"))["DEFAULTS"].copy()
    for variable in ("FOW_BOOK_FILE", "FOW_POLICY_FILE"):
        if variable in env:
            path = pkg / env[variable]
            if not path.is_file():
                raise FileNotFoundError(path)
            env[variable] = str(path)
    env.update(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0", FOW_PRIOR_PYTHON=sys.executable,
               FOW_PRIOR_SCRIPT=str(pkg / "benchmarks/v6_tactical_sampler/server.py"),
               FOW_PRIOR_MODEL=str(pkg / "model"), OPENBLAS_NUM_THREADS="1",
               OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    if name == TARGET:
        env["FOW_RC21_AUDIT"] = "1"
    if fixture_settings:
        if rounds != 4 or any(k not in ("FOW_BELIEF_THREADS","FOW_ENGINE_SECONDS","FOW_WORKERS") for k in fixture_settings):
            raise ValueError("Deterministic fixture settings restricted to four-round twins")
        env.update(fixture_settings)
    inherited = {k: v for k, v in os.environ.items() if not k.startswith("FOW_")}
    with patch.dict(os.environ, {**inherited, **env}, clear=True):
        args = SimpleNamespace(role="candidate", laboratory=True, brain=str(pkg / "bin/brain"),
                               engine=str(pkg / "bin/stockfish14"), seed=seed, rounds=rounds)
        seat = fork.controller.Seat(fork.REPLAY, args, color[0])
    scope.callback(seat.close)
    for worker, role in zip(seat.workers, ("candidate", "standby"), strict=True):
        proc = Path("/proc") / str(worker.proc.pid)
        actual = dict(line.split("=", 1) for line in (proc / "environ").read_bytes().decode().split("\x00")
                      if line.startswith("FOW_"))
        if actual != {k: v for k, v in env.items() if k.startswith("FOW_")}:
            raise ValueError(("Worker did not inherit sealed release settings", name, role))
        argv = (proc / "cmdline").read_bytes().decode().rstrip("\x00").split("\x00")
        if argv[1:] != [role, color[0], str(seed), args.engine, str(rounds)]:
            raise ValueError(("Private seat executable arguments differ", name, role))
    return seat
