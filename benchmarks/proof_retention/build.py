"""Compose qualified bodies without editing either frozen component."""
import subprocess
from pathlib import Path
from benchmarks.submission_composition.study import save,sha

ROOT=Path(__file__).resolve().parents[2]


def build(out):
    proof=ROOT/'benchmarks/proof_sampler_repair/kernel.cpp'
    diagnostic=ROOT/'benchmarks/proof_sampler_repair/diagnostic.cpp'
    body=proof.read_text();include='#include "../persistent_bridge/kernel.cpp"'
    assert body.count(include)==1
    helpers=diagnostic.read_text();assert helpers.count('#include "kernel.cpp"')==1
    source=out/'combined.cpp'
    source.write_text('#include "'+str(ROOT/'benchmarks/carried_histories/diagnostic.cpp')+'"\n'+
                      body.replace(include,'',1)+'\n'+helpers.replace('#include "kernel.cpp"','',1))
    libraries={};commands=[]
    for name,src in [('bridge.so',source),('metrics.so',ROOT/'benchmarks/weighted_frontier/history_metrics.cpp')]:
        cmd=['c++','-std=c++17','-O3','-shared','-fPIC',str(src),'-o',str(out/name)]
        with (out/(name+'.build.log')).open('x') as log:
            subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180)
        libraries[name]=sha(out/name);commands.append(cmd)
    # Component qualification helpers expect these names; all reference exactly
    # the same new binary, never a modified historical artifact.
    for alias in ('proof.so','carried.so'):(out/alias).hardlink_to(out/'bridge.so')
    record=dict(libraries=libraries,commands=commands,generatedSourceSha256=sha(source),
                componentBodies={str(p.relative_to(ROOT)):sha(p) for p in
                    (proof,diagnostic,ROOT/'benchmarks/carried_histories/kernel.cpp',
                     ROOT/'benchmarks/carried_histories/diagnostic.cpp')})
    save(out/'build.json',record)
    return record
