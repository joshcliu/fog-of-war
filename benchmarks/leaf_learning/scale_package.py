"""Build the opt-in scale candidate from the pinned Linux tournament archive."""
import copy
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from benchmarks.opponent_slip.native import replace
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import sha

LABEL = "Fogitos Leaf Scale 1000 RC1"
PARENT = "Fogitos v5 — combined correctness repair"
CONTROL = "FOGITOS_LEAF_SCALE_CONTROL"
CONFIG = "benchmarks/misty_resolve_throughout/configuration.py"
POLICY = "benchmarks/misty_catastrophe_shortcircuit/policy.py"


def build(parent: Path, target: Path):
    with ZipFile(parent) as original, ZipFile(target, "x") as candidate:
        manifest = index(original)
        edits = {}
        for name, before, after in (
            ("launch.py", f"candidate='{PARENT}'", f"candidate='{LABEL}'"),
            (CONFIG, "    return {'enabled': enabled,", """    import os
    current = PROFILES['v1.6']
    assert current.tanh_scale_cp == 500.0
    if os.environ.get('FOGITOS_LEAF_SCALE_CONTROL') != '1':
        PROFILES['v1.6'] = replace(current, tanh_scale_cp=1000.0)
    return {'enabled': enabled,"""),
            (POLICY, "        return move, row", """        from fow_chess.cfr import leaf_eval
        row['leafScale'] = dict(stockfish=self.strategy._engine._stockfish.tanh_scale_cp,
                                material=leaf_eval.tanh_scale_cp(),
                                kingAware=leaf_eval.king_aware_leaf_enabled(),
                                kingBand=leaf_eval.king_band_floor())
        return move, row"""),
        ):
            text = replace(original.read(name).decode(), before, after)
            compile(text, name, "exec")
            edits[name] = text.encode()
        for name, data in edits.items():
            manifest["files"][name] = dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        manifest.update(candidate=LABEL, parentArchiveSha256=sha(parent), ordinaryLeafScaleCp=1000)
        edits["package-manifest.json"] = (json.dumps(manifest, indent=2)+"\n").encode()
        for member in original.infolist():
            data = edits[member.filename] if member.filename in edits else original.read(member)
            candidate.writestr(copy.copy(member), data)
