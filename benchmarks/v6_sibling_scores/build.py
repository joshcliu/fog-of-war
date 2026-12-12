"""Build the two-mode laboratory engine from the source shipped in submitted V6."""
import hashlib
import io
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot

RELEASE = ROOT / "dist/fogitos-deadline-reserve-rc1.zip"
NETWORK = "nn-3475407dc199.nnue"
NETWORK_SHA = "3475407dc19973ea44467678634cce023d620e419770c111cc8937fe6689ec87"
RELEASE_SHA = "a105fa03ba34c20e0fd9fa4b7e10ed48fdc1fcd636730af2133b5fa4f1267dd8"
SWITCH = "FOGITOS_SINGLETON_MULTIPV"
HERE = Path(__file__).resolve().parent
LOCAL = ROOT / "results/local-v6-sibling-scores-2026-11-21-v1"


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError("pinned Stockfish source differs at " + old)
    return text.replace(old, new)


def patch_engine(code):
    code = replace(code, '#include <algorithm>', '#include <algorithm>\n#include <cstdlib>')
    code = replace(code, '  ttHitAverage = TtHitAverageWindow * TtHitAverageResolution / 2;',
                   '''  const char* singletonOption = std::getenv("FOGITOS_SINGLETON_MULTIPV");
  const bool singleton = singletonOption && std::string(singletonOption) == "1"
                      && Limits.depth == 1 && Threads.size() == 1 && !skill.enabled()
                      && int(Options["MultiPV"]) > 1 && multiPV == rootMoves.size()
                      && multiPV > 1 && !Tablebases::RootInTB && Limits.searchmoves.empty();
  ttHitAverage = TtHitAverageWindow * TtHitAverageResolution / 2;''')
    code = replace(code, '          if (pvIdx == pvLast)',
                   '''          if (singleton)
          {
              // Fogitos needs one score for each root move. Search this move alone.
              pvFirst = 0;
              pvLast = pvIdx + 1;
          }
          else if (pvIdx == pvLast)''')
    return replace(code, '          std::stable_sort(rootMoves.begin() + pvFirst, rootMoves.begin() + pvIdx + 1);',
                   '''          if (!singleton || pvIdx + 1 == multiPV)
              std::stable_sort(rootMoves.begin() + pvFirst, rootMoves.begin() + pvIdx + 1);''')


def build(out, scratch):
    if sha(RELEASE) != RELEASE_SHA:
        raise ValueError("release checksum")
    scratch.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(RELEASE) as archive:
        bundle = archive.read("sources/stockfish14/stockfish14-sources.tar.gz")
        with tarfile.open(fileobj=io.BytesIO(bundle)) as src:
            src.extractall(scratch, filter="data")
        folder = scratch / "src"
        (folder/NETWORK).write_bytes(archive.read("sources/stockfish14/" + NETWORK))
    assert sha(folder/NETWORK) == NETWORK_SHA
    path = folder / "search.cpp"
    original = sha(path)
    path.write_text(patch_engine(path.read_text()))
    makefile = folder / "Makefile"
    makefile.write_text(makefile.read_text().replace("-fexperimental-new-pass-manager", ""))
    mac = platform.system() == "Darwin"
    arch = ("apple-silicon" if mac else "armv8") if platform.machine().lower() in ("arm64", "aarch64") else "x86-64"
    compiler = "clang" if mac else "gcc"
    cmd = ["make", "-j4", "build", "ARCH="+arch, "COMP="+compiler]
    with (out/"build.log").open("x") as log:
        subprocess.run(cmd, cwd=folder, stdout=log, stderr=subprocess.STDOUT, check=True)
    binary = out/"stockfish14"
    shutil.copy2(folder/"stockfish", binary)
    receipt = dict(engine=sha(binary), release=RELEASE_SHA, nnue=NETWORK_SHA, compile=cmd,
                   archiveSource=hashlib.sha256(bundle).hexdigest(), originalSearch=original,
                   patchedSearch=sha(path), patcher=sha(Path(__file__)), switch=SWITCH,
                   compiler=subprocess.check_output(["c++","--version"],text=True).splitlines()[0])
    (out/"build.json").write_text(json.dumps(receipt, indent=2)+"\n")
    return binary


if __name__ == "__main__":
    with compute_slot("Build opt-in Stockfish sibling scoring"):
        LOCAL.mkdir(exist_ok=False)
        build(LOCAL, ROOT/".build/v6-sibling-scores-2026-11-21-v1")
