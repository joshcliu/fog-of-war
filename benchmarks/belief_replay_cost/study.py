"""Measure exact v5 update costs and try unused boards on private game histories."""
import argparse
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from benchmarks.paper_clock import study as shared


def replace_once(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f'Frozen source mismatch at {before!r}')
    return source.replace(before, after)


def build(out, fast):
    dest = out / ('cheap-first' if fast else 'original')
    dest.mkdir()
    source = (ROOT / 'native/belief.cpp').read_text()
    source = replace_once(source, 'int fb_observe(void*', 'static std::vector<State>* archive_target=nullptr;\nint fb_observe(void*')
    source = replace_once(source, 'pool.states.swap(committed);pool.started=true;',
                         'pool.states.swap(committed);\n'
                         '        if(sampling && archive_target)archive_target->swap(committed);\n'
                         '        pool.started=true;')
    if fast:
        source = replace_once(source, 'bool matches(const State& s) const',
                             'bool matches_pieces(const State& s) const')
        source = replace_once(source, 'return visible(s,side)==known;',
                             'return true;\n    }\n    bool matches(const State& s) const {\n'
                             '        return matches_pieces(s) && visible(s,side)==known;')
        source = replace_once(source, '(check&&!survived(child,mover)) || !evidence.matches(child)',
                             '!evidence.matches_pieces(child) || (check&&!survived(child,mover)) || visible(child,evidence.side)!=evidence.known')
    (dest / 'belief.cpp').write_text(source)
    shutil.copy(HERE / 'probe.cpp', dest)
    shutil.copy(ROOT / 'benchmarks/deep_clocked_overflow/deep.hpp', dest)
    subprocess.run(['g++', '-std=c++17', '-O3', '-pthread', dest/'probe.cpp', '-o', dest/'probe'], check=True)
    control = subprocess.check_output([dest/'probe', 'control'], text=True)
    return dict(control=control, files={f.name: shared.sha(f) for f in dest.iterdir()})


def private_wire(case):
    with gzip.open(ROOT/case['path'], 'rt') as f:
        g = json.load(f)
    side = case['side']
    seat = int(side == 'black')
    frames = g['frames']
    outcome = g.get('outcome', g)
    assert outcome['failedSide'] == side and outcome['reason'] == case['reason'] and (len(frames)-1)%2 == seat
    if 'trace' in g:
        trace = [t for t in g['trace'] if t['side'] == side]
    else:
        with gzip.open(ROOT/case['trace'], 'rt') as f:
            trace = [json.loads(line) for line in f]
        assert 'empty after deep reserve' in g['privateDiagnostics'][side]
    lines = []
    for i, frame in enumerate(frames):
        lines.append(frame[side])
        if i%2 == seat:
            last = i == len(frames)-1
            lines.append('last' if last else 'turn')
            if not last:
                lines.append('move ' + frames[i+1]['move'])
    return '\n'.join(lines)+'\n', [(t['positions'], t['overflowUpdates']) for t in trace], frames[-1]['clocks'][seat]


def read_trace(directory):
    turns = []
    rescue = None
    for line in (directory/'stdout.txt').read_text().splitlines():
        k, *v = line.split()
        if k == 'T':
            n, overflow, generated, sec, empty, digest = v
            turns.append(dict(size=int(n), overflow=int(overflow), generated=int(generated),
                              seconds=float(sec), empty=bool(int(empty)), digest=digest))
        elif k == 'R':
            parents, rebuild, dfs, ops, visited, exhausted, endpoints = v
            rescue = dict(sourceParents=int(parents), rebuildSeconds=float(rebuild), replaySeconds=float(dfs),
                          operations=int(ops), visited=int(visited), exhausted=bool(int(exhausted)),
                          endpoints=int(endpoints))
        else:
            raise ValueError(line)
    return turns, rescue


def run(planfile):
    p = json.loads(planfile.read_text())
    out = ROOT/p['output']
    out.mkdir(exist_ok=False)
    shutil.copy(planfile, out/'protocol.json')
    for name, digest in (p['hashes'] | p['remoteHashes']).items():
        assert shared.sha(ROOT/name) == digest, name
    shared.save(out/'build.json', {a:build(out, a=='cheap-first') for a in ('original','cheap-first')})
    allocation = shared.hardware(p['resources'], len(p['cases']))
    shared.bounded.LANES = allocation['lanes']
    shared.save(out/'allocation.json', allocation)

    def one(case, lane):
        wire, expected, bank = private_wire(case)
        rows = {}
        recovery = case['mode']=='recover'
        for arm in case['order']:
            dest = out/str(case['seed'])/arm
            r = shared.bounded.run_logged([out/arm/'probe', case['mode'], case['side'], str(case['nativeSeed'])],
                                          dest, lane, input_text=wire, timeout=900)
            assert r['returncode'] == 0, (dest/'stderr.txt').read_text()[-1000:]
            turns, rescue = read_trace(dest)
            assert [(t['size'], t['overflow']) for t in turns[:-1]]==expected
            assert len(turns)==len(expected)+1 and not any(t['empty'] for t in turns[:-1])
            if recovery:
                assert turns[-1]['empty'] and rescue is not None
                assert rescue['operations']==case['expectedSuffix']
                assert rescue['endpoints'] or (rescue['exhausted'] and rescue['visited']==262144)
            rows[arm] = (turns, rescue)
        if len(rows)==2:
            ref, opt = (rows[k][0] for k in ('original','cheap-first'))
            assert [[(k,v) for k,v in t.items() if k!='seconds'] for t in ref]==[[(k,v) for k,v in t.items() if k!='seconds'] for t in opt]
        return dict(seed=case['seed'], side=case['side'], mode=case['mode'], bank=bank, ok=True,
                    final={arm:ts[-1] for arm,(ts,_) in rows.items()}, recovery=rows['original'][1])

    def publish(row):
        with (out/'completed.jsonl').open('a') as f:
            print(json.dumps(row), file=f)
        print(json.dumps(row), flush=True)
    rows = shared.schedule(p['cases'], allocation['lanes'], one, publish)
    shared.save(out/'summary.json', dict(rows=rows, ok=len(rows)==len(p['cases']) and all(r['ok'] for r in rows)))
    if len(rows)!=len(p['cases']) or not all(r['ok'] for r in rows):
        raise RuntimeError('Private replay or equivalence gate failed')


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('plan',type=Path)
    run(ap.parse_args().plan)
