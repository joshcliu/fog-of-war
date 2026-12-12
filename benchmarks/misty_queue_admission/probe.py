"""Queue equivalence and bounded kernel timing; never launches a game."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def save(path, value):
    with Path(path).open('x') as f:
        f.write(json.dumps(value, indent=2)+'\n')


def configure(plan, mode):
    parent = ROOT/plan['parentBuild']
    native = parent/'native' if mode == 'original' else ROOT/plan['build']/'native'
    sys.path[:0] = [str(native), str(parent/'source/src'), str(ROOT/'vendor/mit-starter')]
    import fow_rust
    assert Path(fow_rust.__file__).resolve().is_relative_to(native.resolve())
    assert fow_rust.research_allocator() == 'system'
    assert fow_rust.BoundedBelief.scheduling_self_test() == (8, 4)
    return fow_rust


def contracts(plan, out):
    native = configure(plan, 'off')
    checks, skips = native.BoundedBelief.queue_admission_self_test()
    assert checks > 20000 and skips > 0
    save(out/'result.json', dict(passed=True, completeQueueComparisons=checks,
         skippedAdmissions=skips, defaultOff=True, newGames=0))


def parity(plan, mode, out):
    native = configure(plan, mode)
    import chess
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_bounded.adapter import LedgerEnumerator
    results = []
    for case_index, spec in enumerate(plan['parityCases']):
        data = json.loads((ROOT/spec['path']).read_text())
        assert data['privateInputsOnly'] and data['id'] == spec['id']
        side = data['color'] == 'white'
        for capacity in plan['parityCapacities']:
            history = PrivateHistory(side)
            enum = LedgerEnumerator(side, spec['seed'], capacity=capacity)
            if mode != 'original':
                assert enum.native.queue_admission_stats() == (False, 0)
            if mode == 'on':
                enum.native.enable_fast_queue_admission()
                try:
                    enum.native.enable_fast_queue_admission()
                except ValueError:
                    pass
                else:
                    raise AssertionError('Repeated enable accepted')
            rows = []
            for ply, observation in enumerate(data['observations']):
                obs = history.accept(observation)
                assert history.ply == ply
                if ply:
                    if ((ply-1) % 2 == 0) == side:
                        enum.update_own_move(chess.Move.from_uci(data['ownMoves'][str(ply-1)]), obs)
                    else:
                        enum.update_opp_move(obs)
                if ((ply % 2 == 0) != side):
                    continue
                target = plan['parityWorkPerDecision']
                work = 0
                while work < target and not enum.native.finished():
                    amount = min(4096, target-work)
                    done = enum.native.advance(1., amount)
                    assert done == amount or enum.native.finished(), 'Fixed work hit time guard'
                    work += done
                assert enum.native.audit_queue()
                size = enum.native.size()
                output = enum.native.get_by_index(list(range(size)))
                fingerprint = dict(ply=ply, digest=enum.digest, work=work,
                    stats=enum.native.stats(), scheduling=enum.native.scheduling_stats(),
                    outputSha256=hashlib.sha256(json.dumps(output).encode()).hexdigest())
                row = dict(fingerprint=fingerprint)
                if mode != 'original':
                    enabled, skipped = enum.native.queue_admission_stats()
                    assert enabled == (mode == 'on') and (mode == 'on' or skipped == 0)
                    row.update(pendingFingerprint=enum.native.queue_admission_fingerprint(),
                               skippedAdmissions=skipped)
                rows.append(row)
                if len(rows) == plan['parityDecisions']:
                    break
            assert len(rows) == plan['parityDecisions']
            if mode != 'original':
                try:
                    enum.native.enable_fast_queue_admission()
                except ValueError:
                    pass
                else:
                    raise AssertionError('Late enable accepted')
            results.append(dict(id=spec['id'], capacity=capacity, seed=spec['seed'], rows=rows))
    save(out/'result.json', dict(passed=True, mode=mode, native=str(native.__file__),
         cases=results, privateInputsOnly=True, newGames=0, strengthEvidence=False))


def kernel(plan, profile, out):
    native = configure(plan, 'off')
    spec = plan['kernel']
    rows = []
    # ABBA twice, one new seed per block. Every invocation starts a fresh queue.
    # Save after each completed call so a failed process retains its evidence.
    with (out/'calls.jsonl').open('x') as evidence:
        for seed in spec['seeds']:
            for index, enabled in enumerate((False, True, True, False)):
                start = time.monotonic()
                result = native.BoundedBelief.queue_admission_benchmark(
                    spec['capacity'], spec['steps'], seed, enabled, profile)
                seconds, skips, drops, fingerprint, services, size, tickets = result
                row = dict(seed=seed, order=index, enabled=enabled, seconds=seconds,
                    skippedAdmissions=skips, drops=drops, fingerprint=fingerprint,
                    services=services, size=size, tickets=tickets,
                    wholeCallSeconds=time.monotonic()-start)
                evidence.write(json.dumps(row)+'\n'); evidence.flush(); rows.append(row)
                assert seconds > 0 and 0 <= skips <= drops
                if not enabled or profile == 'unfilled':
                    assert skips == 0
                else:
                    assert skips > 0
            block = rows[-4:]
            signature = lambda r: tuple(r[k] for k in ('drops','fingerprint','services','size','tickets'))
            assert all(signature(r) == signature(block[0]) for r in block)
    old = sum(r['seconds'] for r in rows if not r['enabled'])
    new = sum(r['seconds'] for r in rows if r['enabled'])
    save(out/'result.json', dict(passed=True, profile=profile, calls=rows,
        originalSeconds=old, optimizedSeconds=new, ratio=new/old,
        kernelOnly=True, newGames=0, strengthEvidence=False))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--stage', choices=('contracts','parity','kernel'), required=True)
    p.add_argument('--mode', choices=('original','off','on'))
    p.add_argument('--profile', choices=('mixed','unfilled','reject'))
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    if a.stage == 'contracts': contracts(plan, a.output)
    elif a.stage == 'parity': parity(plan, a.mode, a.output)
    else: kernel(plan, a.profile, a.output)
