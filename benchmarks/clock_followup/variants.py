"""Build small, mechanically audited variants of the pinned four-second actor."""
import hashlib
import json
from pathlib import Path
import shutil

POLICY = 'benchmarks/misty_catastrophe_shortcircuit/policy.py'
SOLVER = 'correctness/source/src/fow_chess/cfr/gt_cfr.py'


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def build(parent, destination, roots, settle):
    if roots not in (32, 64):
        raise ValueError(roots)
    shutil.copytree(parent, destination)
    manifest_path = destination/'package-manifest.json'
    manifest = json.loads(manifest_path.read_text())
    changed = {}

    def patch(name, before, after):
        path = destination/name
        source = path.read_text()
        if source.count(before) != 1:
            raise ValueError(f'Expected exactly one edit site in {name}')
        source = source.replace(before, after)
        compile(source, name, 'exec')
        path.write_text(source)
        entry = dict(sha256=sha(path), bytes=path.stat().st_size)
        changed[name] = manifest['files'][name] = entry

    if roots == 64:
        patch(POLICY, '        self.strategy._i_sample_size = 32\n',
              '        self.strategy._i_sample_size = 64\n')
    if settle:
        anchor = '    initial_expansions = expansions_done\n'
        patch(SOLVER, anchor, anchor + '''    # Preserve time for publishing the final decision under the parent's clock.
    refinement_end = min(loop_start + loop_seconds, turn.search_deadline - .4)
    if time_budget_seconds is not None:
        refinement_end = min(refinement_end, t_start + time_budget_seconds)
    effective_window = max(0., refinement_end - loop_start)
    last_expansion_start = loop_start + .8 * effective_window
    turn.study_clock.update(settlePasses=0, effectiveWindow=effective_window)
''')
        gate = '        if _bounded.expansion_budget_available(expansions_done, expansion_budget) and _bounded.expansion_allowed(eng):'
        patch(SOLVER, gate, '''        solving_fixed_tree = time.monotonic() >= last_expansion_start
        if solving_fixed_tree:
            turn.study_clock['settlePasses'] += 1
            turn.study_clock.setdefault('expansionsAtSettle', expansions_done-initial_expansions)
        if not solving_fixed_tree and _bounded.expansion_budget_available(expansions_done, expansion_budget) and _bounded.expansion_allowed(eng):''')
    if changed:
        manifest_path.write_text(json.dumps(manifest, sort_keys=True))
    return dict(manifest=sha(manifest_path), changed=sorted(changed))
