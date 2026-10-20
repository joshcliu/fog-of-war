"""Build the original native FoW enumeration backend; no downloads required."""
import hashlib
import json
from pathlib import Path
import platform
import subprocess

ROOT=Path(__file__).resolve().parents[1]

def main():
    source=ROOT/'native/belief.cpp'
    output=ROOT/'reference/assets/libfogbelief.so'
    output.parent.mkdir(parents=True,exist_ok=True)
    compiler='clang++' if platform.system()=='Darwin' else 'g++'
    command=[compiler,'-std=c++17','-O3','-DNDEBUG','-fPIC','-shared','-Wall','-Wextra',str(source),'-o',str(output)]
    subprocess.run(command,check=True)
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    manifest={'command':command,'sourceSha256':sha(source),'binarySha256':sha(output),
              'compiler':subprocess.check_output([compiler,'--version'],text=True).splitlines()[0]}
    (output.parent/'native-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(manifest,indent=2))

if __name__=='__main__':main()
