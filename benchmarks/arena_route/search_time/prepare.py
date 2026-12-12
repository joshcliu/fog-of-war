#!/usr/bin/env python3
"""Unpack frozen v7 twice on the compute host and rebuild one copy with a configurable search limit.

  prepare.py WORKSPACE     # expects WORKSPACE/fogitos-v7-tactical32.zip
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

RELEASE = 'c809cc4d1d8b590748d4b4a15fa48589d204548cc072c1c54e20ae8d818a9258'
OLD_CALL = 'std::min(1.,std::max(.01,(bank-elapsed-.5)/2))'
NEW_CALL = 'std::min(search_cap,std::max(.01,(bank-elapsed-.5)/2))'
OLD_MODE = 'const char* mode=std::getenv("FOW_TACTICAL32");'
NEW_MODE = (OLD_MODE + '\n        const char* cap_text=std::getenv("FOW_SEARCH_CAP");'
            '\n        const double search_cap=cap_text?std::stod(cap_text):1.;')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    work = Path(sys.argv[1]).resolve()
    archive = work / 'fogitos-v7-tactical32.zip'
    if sha(archive) != RELEASE:
        raise SystemExit('Archive is not the frozen v7 release')
    stock, cap = work / 'v7-stock', work / 'v7-cap'
    for target in (stock, cap):
        if target.exists():
            raise SystemExit(f'{target} already exists; refusing to overwrite')
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(stock)
    subprocess.run(['bash', 'build.sh'], cwd=stock, check=True)
    shutil.copytree(stock, cap)
    source = cap / 'native/brain.cpp'
    text = source.read_text()
    if text.count(OLD_CALL) != 1 or text.count(OLD_MODE) != 1:
        raise SystemExit('Frozen source does not contain the expected search-limit expression')
    source.write_text(text.replace(OLD_CALL, NEW_CALL).replace(OLD_MODE, NEW_MODE))
    subprocess.run(['c++', '-O3', '-std=c++17', '-pthread', 'native/brain.cpp', '-o', 'bin/brain'],
                   cwd=cap, check=True)
    record = dict(release=RELEASE, stockBrain=sha(stock / 'bin/brain'), capBrain=sha(cap / 'bin/brain'),
                  capSource=sha(source),
                  compiler=subprocess.run(['c++', '--version'], capture_output=True, text=True).stdout.splitlines()[0])
    (work / 'prepared.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
