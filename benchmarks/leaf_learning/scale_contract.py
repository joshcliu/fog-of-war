"""Exercise the scoring paths in an isolated interpreter with the packaged modules."""
import math
from pathlib import Path
import sys

package=Path(sys.argv[1]).resolve()
sys.path[:0]=[str(package/"correctness/native"),str(package/"correctness/source/src"),str(package/"runtime/site-packages")]
import chess
import chess.engine
from fow_chess.cfr import leaf_eval as material
from fow_chess.cfr import leaf_eval_stockfish as sf
from fow_chess.evaluator import material_score

assert all(Path(m.__file__).resolve().is_relative_to(package) for m in (chess, material, sf))
material.set_king_aware_leaf(True)
quiet=chess.Board("6k1/8/8/8/8/8/4R3/K7 w - - 0 1")
exposed=chess.Board("4k3/8/8/8/8/8/4R3/K7 w - - 0 1")
assert material_score(quiet, chess.WHITE)==500
for scale in (500.,1000.):
    material.set_tanh_scale_cp(scale)
    for pov in (chess.WHITE,chess.BLACK):
        sign=1 if pov else -1
        assert material.material_leaf_eval(exposed,pov)==sign
        for cp in (-1500,-500,0,500,1500):
            score=chess.engine.PovScore(chess.engine.Cp(cp),chess.WHITE)
            expected=math.tanh(sign*cp/scale)
            assert abs(sf._score_to_eval(score,pov,scale)-expected)<1e-12
            assert abs(sf._lean_score_to_eval("cp",cp,chess.WHITE,pov,scale)-expected)<1e-12
        assert abs(material.material_leaf_eval(quiet,pov)-math.tanh(sign*500/scale))<1e-12
print("Both scales, both perspectives, quiet material, Stockfish and immediate king capture passed.",flush=True)
