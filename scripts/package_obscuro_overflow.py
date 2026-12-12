"""Package the tested November 18 Fogitos Obscuro build from verified Linux assets."""
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "results/sketch5-obscuro-overflow-paper-50-2026-11-18-v1"
ASSETS = ROOT / "results/sketch5-obscuro-overflow-arena-release-2026-11-18/assets"
ENTRY = ROOT / "submission/obscuro_overflow"
OUTPUT = ROOT / "dist/fogitos-obscuro-overflow.zip"
PLAN = ROOT / "benchmarks/plans/sketch5-obscuro-overflow-50-2026-11-18-v1.json"

def main():
    plan = json.loads(PLAN.read_text())
    review = json.loads((STUDY / "verified-match-review.json").read_text())
    if hashlib.sha256(PLAN.read_bytes()).hexdigest() != review["registeredPlanSha256"]:
        raise ValueError("Experiment protocol checksum mismatch")
    files = {name: ENTRY / name for name in ("run.sh", "build.sh", "launch.py", "README.md")}
    files.update({
        "bin/obscuro": STUDY / "obscuro",
        "bin/stockfish14": ASSETS / "stockfish14",
        "thp_policy.py": ROOT / "submission/misty_v1_compatible/thp_policy.py",
        "STOCKFISH-COPYING.txt": ROOT / "reference/assets/Stockfish-COPYING.txt",
    })
    for name in ("stockfish14-sources.tar.gz", "Makefile", "nn-3475407dc199.nnue"):
        files["sources/stockfish14/" + name] = ASSETS / name
    pins = {name: value for name, value in plan["hashes"].items() if name.startswith("native/")}
    files.update({name: ROOT / name for name in pins})
    pins.update({
        "bin/obscuro": review["binarySha256"],
        "bin/stockfish14": plan["remoteHashes"][plan["stockfish"]],
        "sources/stockfish14/nn-3475407dc199.nnue": "3475407dc19973ea44467678634cce023d620e419770c111cc8937fe6689ec87",
        "thp_policy.py": "5ae75c8e568d88d7ee4fc63049b35eb56dd3b2328d9ac64b53b1b247c1ce4a29",
    })
    temporary = OUTPUT.with_suffix(".tmp")
    checksums = []
    def write(z, name, data):
        info = ZipInfo(name, date_time=(2026, 11, 18, 0, 0, 0))
        executable = name.startswith("bin/") or name.endswith(".sh")
        info.create_system = 3
        info.external_attr = (0o100755 if executable else 0o100644) << 16
        z.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=6)

    with ZipFile(temporary, "w") as archive:
        for name, path in sorted(files.items()):
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            if name in pins and digest != pins[name]:
                raise ValueError("Checksum mismatch for " + name)
            checksums.append(f"{digest}  {name}\n")
            write(archive, name, data)
        write(archive, "SHA256SUMS", "".join(checksums).encode())
    with ZipFile(temporary) as archive:
        if archive.testzip() or sum(i.file_size for i in archive.infolist()) > 512 * 1024**2:
            raise ValueError("Invalid ZIP or excessive expanded size")
    if temporary.stat().st_size > 128 * 1024**2:
        raise ValueError("ZIP exceeds the official size limit")
    temporary.replace(OUTPUT)
    print(hashlib.sha256(OUTPUT.read_bytes()).hexdigest(), OUTPUT)

if __name__ == "__main__":
    main()
