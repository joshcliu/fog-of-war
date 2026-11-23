"""Build a study-only Fogitos payload from the immutable qualified archive."""
import hashlib
import json
from pathlib import Path

from benchmarks.submission_composition.study import unpack


def prepare(archive, digest, destination):
    manifest = unpack(archive, destination, digest)
    changes = {}

    def edit(name, old, new):
        path = destination / name
        source = path.read_text()
        if source.count(old) != 1:
            raise ValueError(f'Unexpected upstream source in {name}: {old!r}')
        patched = source.replace(old, new)
        compile(patched, str(path), 'exec')
        path.write_text(patched)
        entry = dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), bytes=path.stat().st_size)
        manifest['files'][name] = entry
        changes[name] = entry

    edit('benchmarks/misty_catastrophe_shortcircuit/policy.py',
         'self.strategy._i_sample_size = 128', 'self.strategy._i_sample_size = 32')
    eng = 'correctness/source/src/fow_chess/cfr/gt_cfr.py'
    anchor = '    for t in _bounded.refinement_iterations(iterations):'
    edit(eng, anchor, '''    loop_seconds = int(os.environ['FOGITOS_STUDY_LOOP_SECONDS'])
    if loop_seconds not in (1, 2, 4):
        raise ValueError('Unexpected study budget')
    loop_start = time.monotonic()
    turn = _bounded.CURRENT
    turn.study_start = loop_start
    turn.study_clock = dict(seconds=loop_seconds, expansions=0, iterations=0)
    initial_expansions = expansions_done
    for t in _bounded.refinement_iterations(iterations):
        if t and time.monotonic() - loop_start >= loop_seconds:
            break''')
    marker = '            turn.refinement_completed_iterations = iters_completed'
    edit(eng, marker, marker + '''
            turn.study_clock.update(expansions=expansions_done-initial_expansions,
                                    iterations=iters_completed, elapsed=time.monotonic()-loop_start)''')
    # Keep the original publication reserve and outer turn limit. The explicit
    # cap is checked between complete iterations, never partway through a pass.
    edit('correctness/source/src/fow_bounded.py',
         'target = min(5., .8 * increment', 'target = min(8. if increment == 8 else 5., .8 * increment')
    adapter = 'benchmarks/misty_deadline_contract/adapter.py'
    marker = 'beliefSeconds=belief_seconds,inputClockSeconds=clock,budgetSeconds=allowance,'
    edit(adapter, marker, marker + '\n                searchClock=getattr(turn,"study_clock",None),')
    (destination/'package-manifest.json').write_text(json.dumps(manifest, sort_keys=True))
    return changes
