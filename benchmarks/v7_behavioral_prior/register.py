"""Pin the Linux field comparison after its independent local qualification."""
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MODULE = Path(__file__).resolve().parent
STUDY = "sketch5-v7-behavioral-entry-field-2026-11-22-v1"
QUALIFICATION = ROOT / "results/local-v7-behavioral-entry-2026-11-22-v1"
BASE = ROOT / "benchmarks/plans/sketch5-v7-compiled-view-field-2026-11-22-v2.json"


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def register():
    prior = read(BASE)
    design = read(MODULE / "protocol.json")
    assert design == read(QUALIFICATION / "protocol.json")
    assert read(QUALIFICATION / "result.json")["qualifies"]
    pins = read(QUALIFICATION / "build.json")
    table = QUALIFICATION / "deployment-table.txt"
    body = (QUALIFICATION / "table.tsv").read_bytes()
    assert hashlib.sha256(body).hexdigest() == pins["table"]
    if table.exists():
        assert table.read_bytes() == body
    else:
        table.write_bytes(body)
    plan = {k: prior[k] for k in (
        "frozenExperiment", "release", "modelPython", "reserveBrain", "stockfish",
        "mistyArchive", "auxiliarySpec", "resources", "opponents", "remoteHashes",
    )}
    hashes = prior["hashes"].copy()
    files = [MODULE / name for name in ("protocol.json", "entry.hpp", "contract.cpp",
             "build.py", "compile_table.py", "qualify.py", "field.py", "register.py")]
    files += [QUALIFICATION / name for name in ("build.json", "table.json", "parity.json",
              "result.json", "roster.json", "sealed.json", "protocol.json")]
    files.append(table)
    for name, sha in pins["sources"].items():
        source = QUALIFICATION / "sources" / name
        assert digest(source) == sha, name
        if name in ("brain.cpp", "search.hpp", "entry.hpp", "entry_contract.cpp"):
            files.append(source)
        else:
            frozen = ROOT / plan["frozenExperiment"] / "sources" / name
            assert digest(frozen) == sha, name
    for path in files:
        hashes[str(path.relative_to(ROOT))] = digest(path)
    assert all(digest(ROOT / path) == sha for path, sha in hashes.items())
    plan.update(id=STUDY, output="results/" + STUDY, question=design["question"],
                qualification=str(QUALIFICATION.relative_to(ROOT)), table=str(table.relative_to(ROOT)),
                hashes=hashes, arms=["off", "weighted"], playing=design["fieldIfQualified"],
                clock=[180, 2], safetyClock=[90, 2], pairsPerOpponent=24,
                probeSeed=2684000001, safetySeed=2684010001, firstSeed=2684020001,
                bootstrapSeed=2684000043)
    dest = ROOT / "benchmarks/plans" / (STUDY + ".json")
    if dest.exists():
        assert read(dest) == plan, "Registered plan already exists with different inputs"
    else:
        dest.write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n")
    print(dest.relative_to(ROOT))


if __name__ == "__main__":
    register()
