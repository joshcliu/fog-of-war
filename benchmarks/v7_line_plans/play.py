"""Run the local line-pressure research player on the normal arena stdio protocol."""
import argparse
import json
import os
from pathlib import Path
import shlex
import sys
import tempfile
from types import SimpleNamespace

from benchmarks.v5_deadline_reserve.player import play
from benchmarks.v6_tactical_sampler.verify_release import scorer_env
from benchmarks.v7_alias_attack.local_check import digest
from benchmarks.v7_line_plans.study import KERNELS, MODES, OUT, PLAN, ROOT, read


def configuration(variant):
    if variant in MODES:
        return [variant,variant]
    frozen=OUT/'frozen.json'
    if not frozen.is_file():
        raise SystemExit('The selection games have not yet produced a frozen configuration.')
    modes=read(frozen)['selected'][variant]
    if len(modes)!=2 or any(m not in MODES for m in modes):
        raise ValueError('invalid frozen seat configuration')
    return modes


def worker_script(modes,baseline,built):
    def command(mode):
        if mode=='ordinary':
            return shlex.join([str(baseline)])
        return shlex.join(['env','FOW_LINE_PLAN='+mode,'FOW_LINE_READOUT=playing',str(built)])
    return ('#!/bin/sh\ncase "$2" in\n'
            f'  w) exec {command(modes[0])} "$@" ;;\n'
            f'  b) exec {command(modes[1])} "$@" ;;\n'
            '  *) exit 2 ;;\nesac\n')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--variant',choices=(*MODES,*KERNELS),required=True,
                        help='Use a prespecified plan in both seats, or a seat-specific frozen selection.')
    parser.add_argument('--seed',type=int,default=1)
    parser.add_argument('--metrics',type=Path)
    parser.add_argument('--show',action='store_true',help='Verify artifacts and print the selected plans without starting a game.')
    args=parser.parse_args()
    p=read(PLAN)
    qualified=read(OUT/'qualification.json')
    baseline=ROOT/p['brain']
    built=OUT/'brain'
    assert digest(PLAN)==qualified['plan'] and digest(built)==qualified['executable']
    assert digest(baseline)==p['pins'][p['brain']] and digest(ROOT/p['engine'])==p['pins'][p['engine']]
    model_pins={name:h for name,h in p['pins'].items() if Path(name).parent==Path(p['model'])}
    assert model_pins and all(digest(ROOT/name)==h for name,h in model_pins.items())
    modes=configuration(args.variant)
    if args.show:
        print(json.dumps(dict(white=modes[0],black=modes[1],candidate=qualified['executable'],
                              protocol=qualified['plan']),indent=2))
        return
    for name in ('FOW_LINE_PLAN','FOW_LINE_READOUT'):
        os.environ.pop(name,None)
    os.environ.update(scorer_env(ROOT,sys.executable),FOW_PRIOR_MODEL=str(ROOT/p['model']),
                      OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    with tempfile.TemporaryDirectory(prefix='fogitos-lines-') as directory:
        worker=Path(directory)/'worker'
        worker.write_text(worker_script(modes,baseline,built))
        worker.chmod(0o700)
        play(SimpleNamespace(brain=str(worker),engine=str(ROOT/p['engine']),seed=args.seed,rounds=0,
                             metrics=args.metrics,role='candidate',laboratory=False))


if __name__=='__main__':
    main()
