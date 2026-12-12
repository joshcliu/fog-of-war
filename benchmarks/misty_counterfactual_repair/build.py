"""Isolated source and wheel; never mutate the frozen runtime or its defaults."""
import json
from pathlib import Path
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[2]


def replace_once(text, old, new):
    assert text.count(old) == 1, old[:100]
    return text.replace(old, new)


def prepare(plan):
    source = ROOT/plan['source']
    build = ROOT/plan['build']
    build.mkdir(parents=True, exist_ok=False)
    copied = build/'source'
    # No target/cache/artifact copy; this directory is a new immutable candidate.
    for sub in ('fow_rust', 'src'):
        shutil.copytree(source/sub, copied/sub,
            ignore=shutil.ignore_patterns('target', '__pycache__', '*.egg-info'))
    native = copied/'fow_rust/src/lib.rs'
    text = native.read_text()
    text = replace_once(text, '/// Read-only value of a node under the CURRENT strategy profile of both',
        (ROOT/'benchmarks/misty_counterfactual_repair/reach.rs.inc').read_text() +
        '\n/// Read-only value of a node under the CURRENT strategy profile of both')
    text = replace_once(text, '    // --- solution / snapshot accessors (read-side, for parity + extraction) ---',
        (ROOT/'benchmarks/misty_counterfactual_repair/method.rs.inc').read_text() +
        '\n    // --- solution / snapshot accessors (read-side, for parity + extraction) ---')
    native.write_text(text)
    py = copied/'src/fow_chess/cfr/gt_cfr.py'
    text = py.read_text()
    text = replace_once(text, '    # Convergence early-stop (FOW_V2_EARLY_STOP):',
        '    _cf_reach = os.environ.get("FOW_EQ_CF_REACH") == "1"\n'
        '    if _cf_reach and not ((_iterative_gadget and _gadget_merged) or\n'
        '                              (not _iterative_gadget and _merged_eq)):\n'
        '        raise ValueError("CF reach requires merged full-width configuration")\n\n'
        '    # Convergence early-stop (FOW_V2_EARLY_STOP):')
    text = replace_once(text, '                eng.equilibrium_pass_merged_weighted(\n'
        '                    root_ids, persp_white, _gadget_weights\n                )',
        '                if _cf_reach:\n'
        '                    eng.equilibrium_pass_reach_weighted(root_ids, persp_white, _gadget_weights)\n'
        '                else:\n'
        '                    eng.equilibrium_pass_merged_weighted(root_ids, persp_white, _gadget_weights)')
    text = replace_once(text, '            eng.equilibrium_pass_merged(root_ids, persp_white)',
        '            if _cf_reach:\n'
        '                eng.equilibrium_pass_reach_weighted(root_ids, persp_white, [1.] * len(root_ids))\n'
        '            else:\n'
        '                eng.equilibrium_pass_merged(root_ids, persp_white)')
    py.write_text(text)
    changed = []
    for p in copied.rglob('*'):
        if p.is_file() and p.read_bytes() != (source/p.relative_to(copied)).read_bytes():
            changed.append(str(p.relative_to(copied)))
    assert sorted(changed) == ['fow_rust/src/lib.rs', 'src/fow_chess/cfr/gt_cfr.py']
    return changed


def unpack(build):
    wheels = list((build/'wheels').glob('*.whl'))
    assert len(wheels) == 1
    dest = build/'native'
    dest.mkdir()
    with zipfile.ZipFile(wheels[0]) as wheel:
        for name in wheel.namelist():
            assert (dest/name).resolve().is_relative_to(dest.resolve())
        wheel.extractall(dest)
    assert len(list(dest.rglob('*.so'))) == 1
