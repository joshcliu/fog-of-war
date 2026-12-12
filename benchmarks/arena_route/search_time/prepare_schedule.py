#!/usr/bin/env python3
"""Build a copy of frozen v7 whose search limit can be higher for the first own moves.

  prepare_schedule.py WORKSPACE     # expects WORKSPACE/v7-stock

FOW_SEARCH_CAP sets the limit in seconds (default 1, as submitted). The first
FOW_SEARCH_EARLY_TURNS own moves use FOW_SEARCH_CAP_EARLY instead. With nothing
set the worker behaves as submitted v7.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

OLD_CALL = 'std::min(1.,std::max(.01,(bank-elapsed-.5)/2))'
NEW_CALL = 'std::min(seq<=early_turns?early_cap:search_cap,std::max(.01,(bank-elapsed-.5)/2))'
OLD_MODE = 'const char* mode=std::getenv("FOW_TACTICAL32");'
NEW_MODE = (OLD_MODE + '\n        const char* cap_text=std::getenv("FOW_SEARCH_CAP");'
            '\n        const double search_cap=cap_text?std::stod(cap_text):1.;'
            '\n        const char* early_text=std::getenv("FOW_SEARCH_CAP_EARLY");'
            '\n        const double early_cap=early_text?std::stod(early_text):search_cap;'
            '\n        const char* turns_text=std::getenv("FOW_SEARCH_EARLY_TURNS");'
            '\n        const size_t early_turns=turns_text?std::stoul(turns_text):0;')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    work = Path(sys.argv[1]).resolve()
    stock, target = work / 'v7-stock', work / 'v7-schedule'
    if target.exists():
        raise SystemExit(f'{target} already exists; refusing to overwrite')
    subprocess.run(['sha256sum', '--check', '--quiet', 'SHA256SUMS'], cwd=stock, check=True)
    shutil.copytree(stock, target)
    source = target / 'native/brain.cpp'
    text = source.read_text()
    if text.count(OLD_CALL) != 1 or text.count(OLD_MODE) != 1:
        raise SystemExit('Frozen source does not contain the expected search-limit expression')
    source.write_text(text.replace(OLD_CALL, NEW_CALL).replace(OLD_MODE, NEW_MODE))
    subprocess.run(['c++', '-O3', '-std=c++17', '-pthread', 'native/brain.cpp', '-o', 'bin/brain'],
                   cwd=target, check=True)
    record = dict(package=target.name, stockBrain=sha(stock / 'bin/brain'), brain=sha(target / 'bin/brain'),
                  source=sha(source))
    (work / 'v7-schedule.prepared.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
