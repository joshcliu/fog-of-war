"""Identify each local player from its launch command or an archived two-seat protocol."""

from functools import lru_cache
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
V4 = "results/sketch5-fogitos-v5-release-2026-11-07-v1"
V5 = "results/sketch5-obscuro-overflow-paper-50-2026-11-18-v1"
V6 = "results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1"
V7 = "results/sketch5-v6-tactical-sampler-games-2026-11-21-v1"
ARCHIVES = {
    4: "fogitos-v5.zip",
    5: "fogitos-obscuro-overflow.zip",
    6: "fogitos-deadline-reserve-rc1.zip",
    7: "fogitos-v7-tactical32.zip",
}
PATCH = "benchmarks/misty_catastrophe_shortcircuit/"
MARKERS = ["arena_logging.py", PATCH + "adapter.py", PATCH + "combined_adapter.py"]
NATIVE = ["native/reserve.hpp", "native/deep.hpp"]
SIDES = ("white", "black")


def read(p):
    return json.loads(p.read_bytes())


@lru_cache(None)
def rule_bytes(version, name):
    with ZipFile(ROOT / "dist" / ARCHIVES[version]) as z:
        return z.read(name)


@lru_cache(None)
def protocol(study):
    local = ROOT / "results" / study / "protocol.json"
    standard = ROOT / "benchmarks/plans" / (study + ".json")
    for p in (local, standard):
        if p.is_file():
            return read(p), str(p.relative_to(ROOT))
    return {}, None


def same_markers(path, names, version, file_names):
    return all(
        (path / n).is_file() and (path / n).read_bytes() == rule_bytes(version, k)
        for k, n in zip(names, file_names)
    )


def actor_argument(cmd):
    if not cmd:
        return None
    for flag in ("--brain", "--payload"):
        if flag in cmd:
            return cmd[cmd.index(flag) + 1].split("/fog-of-war/")[-1]
    for token in reversed(cmd):
        if token.endswith(
            (
                "/launch.py",
                "/adapter.py",
                "/baseline.py",
                "/greedy.py",
                "/obscuro",
                "/run.sh",
                "/bot.py",
            )
        ):
            return token.split("/fog-of-war/")[-1]
    return None


@lru_cache(None)
def identify(actor):
    if not actor:
        return None
    fixed = {
        V4 + "/relocated": 4,
        V4 + "/relocated/launch.py": 4,
        V5 + "/obscuro": 5,
        V6 + "/brain": 6,
        V7 + "/brain": 7,
    }
    if actor in fixed:
        return (fixed[actor], "submitted artifact: " + actor)
    path = ROOT / actor
    parts = Path(actor).parts
    if len(parts) < 2 or parts[0] not in ("results", ".build"):
        return None
    study = parts[1]
    plan, record = protocol(study)
    if path.name == "launch.py":
        if same_markers(path.parent, MARKERS, 4, MARKERS):
            return (
                4,
                "launched package matches submitted v4 logging and both short-circuit adapter modules: "
                + actor,
            )
        if (
            path.parent.name == "arena-v4"
            and plan.get("arenaV4") == V4 + "/fogitos-v5.zip"
        ):
            return (4, record + "#arenaV4")
        if (
            study == "sketch5-full-menu-search-games-2026-11-16-v1"
            and plan.get("parent") == V4 + "/fogitos-v5.zip"
        ):
            return (4, record + "#parent")
        if study in (
            "sketch5-obscuro-roots-carry-2026-11-18-v1",
            "sketch5-search-clock-2026-11-18-rc2",
            "sketch5-fogitos-four-second-50-2026-11-18-v1",
            "sketch5-obscuro-overflow-50-2026-11-18-v1",
            "sketch5-obscuro-reference-thp-2026-11-18-v1",
        ):
            if plan.get("release") == V4 + "/fogitos-v5.zip" and path.parent.name in (
                "v5",
                "misty",
            ):
                return (4, record + "#release")
            if (
                study
                in (
                    "sketch5-search-clock-2026-11-18-rc2",
                    "sketch5-fogitos-four-second-50-2026-11-18-v1",
                )
                and path.parent.name == "clock"
            ):
                arc = ROOT / plan["clockArchive"]
                if arc.is_file():
                    with ZipFile(arc) as z:
                        if all(z.read(k) == rule_bytes(4, k) for k in MARKERS):
                            return (4, record + "#clockArchive")
        return None
    if (
        study == "sketch5-obscuro-roots-carry-2026-11-18-v1"
        and path.name == "obscuro"
        and plan.get("original") == V5 + "/obscuro"
    ):
        return (5, record + "#original and benchmarks/obscuro_factorial/study.py")
    if path.name == "brain" or (
        study == "sketch5-v7-scheduled-opening-200-2026-11-22-v1"
        and path.name in ("phase", "short", "long")
    ):
        source = ROOT / "results" / study / "sources"
        if same_markers(source, NATIVE, 6, [Path(n).name for n in NATIVE]):
            return (
                6,
                "launched native build with submitted v6 reserve and deep recovery sources: "
                + actor,
            )
        if study.startswith(
            (
                "sketch5-v6-",
                "sketch5-v7-",
                "sketch5-v8-",
                "sketch5-rc1-",
                "sketch5-v5-deadline-",
            )
        ):
            if (
                plan.get("frozenSource", "").startswith("Submitted Fogitos v6.")
                or plan.get("frozenParent")
                == "results/sketch5-v6-misty-transfers-2026-11-20-v1"
            ):
                return (6, record + "#frozenSource/frozenParent")
            # Positive evidence that this study derives its native worker from the release.
            for key in (
                "base",
                "originalBrain",
                "frozenExperiment",
                "source",
                "parent",
                "arenaSource",
                "sources",
            ):
                val = plan.get(key)
                for base, floor in ((V7, 7), (V6, 6)):
                    if isinstance(val, str) and (
                        val == base or val.startswith(base + "/")
                    ):
                        return (floor, record + "#" + key + " -> " + actor)
            if (
                study == "sketch5-v7-scheduled-opening-200-2026-11-22-v1"
                and plan.get("frozenExperiment") == V7
            ):
                return (7, record + "#frozenExperiment")
    return None


@lru_cache(2048)
def seats(raw_folder, study):
    d = Path(raw_folder)
    for file in ("receipt.json", "commands.json"):
        p = d / file
        if not p.is_file():
            continue
        record = read(p)
        argv = record.get("commands") if isinstance(record, dict) else record
        if isinstance(argv, dict) and all(s in argv for s in SIDES):
            argv = [argv[s] for s in SIDES]
        if (
            isinstance(argv, list)
            and len(argv) == 2
            and all(isinstance(c, list) for c in argv)
        ):
            args = [actor_argument(cmd) for cmd in argv]
            result = []
            for actor, cmd in zip(args, argv):
                proof = identify(actor)
                if "--plan" in cmd and any(
                    arg.endswith(
                        (
                            "/suffix_witness/controller_wire.py",
                            "/public_prior_games/wire.py",
                        )
                    )
                    for arg in cmd
                ):
                    runplan = cmd[cmd.index("--plan") + 1].split("/fog-of-war/")[-1]
                    configuration = ROOT / runplan
                    if (
                        configuration.is_file()
                        and read(configuration).get("opponent", {}).get("root")
                        == V4 + "/relocated"
                    ):
                        proof = (4, runplan + "#opponent.root used by the private wire")
                        actor = next(
                            arg.split("/fog-of-war/")[-1]
                            for arg in cmd
                            if arg.endswith(("controller_wire.py", "/wire.py"))
                        )
                if (
                    proof
                    and "--role" in cmd
                    and cmd[cmd.index("--role") + 1] == "plain"
                    and proof[0] >= 6
                ):
                    proof = (5, proof[1] + "; plain submitted-v5 mode")
                result.append((proof, actor))
            return result
    plan, proof = protocol(study)
    if (
        study
        in (
            "sketch5-v6-paired-preference-2026-11-21-v1",
            "sketch5-v6-forced-pairs-2026-11-20-v1",
            "sketch5-v6-allocation-repeat-signal-2026-11-20-v1",
        )
        and (d / "spec.json").exists()
    ):
        spec = read(d / "spec.json")
        if spec.get("opponent") in ("plain", "candidate") and spec.get("side") in (
            0,
            1,
        ):
            versions = [6, 6]
            versions[1 - spec["side"]] = 5 if spec["opponent"] == "plain" else 6
            return [
                (
                    (v, proof + " + " + str((d / "spec.json").relative_to(ROOT))),
                    "v" + str(v) + " fork",
                )
                for v in versions
            ]
    if study == "sketch5-private-teacher-2026-11-14-v2" and d.name.startswith("game-"):
        spec = plan["games"][int(d.name.split("-")[1])]
        if (
            spec["opponent"] == "selfplay"
            and plan.get("releaseSha256")
            == "55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d"
        ):
            return [((4, proof + "#teacher/selfplay"), "v4 teacher")] * 2
    return [(None, None)] * 2
