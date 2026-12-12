"""Check conditional mass semantics on privately indistinguishable boards."""
from collections import Counter
import chess
import numpy as np
from referee import FowBoard,observation
from benchmarks.conditional_king.policy import FEATURES,Reader,controls,predict,solve_weights


def qualify(rates):
    # The white king sees b1, a2, and b2. Either black king is hidden from it.
    worlds=[FowBoard(f) for f in ("4k3/8/8/8/8/8/8/K7 w - - 0 1",
                                  "6k1/8/8/8/8/8/8/K7 w - - 0 1",
                                  "6k1/7p/8/8/8/8/8/K7 w - - 0 1")]
    view=observation(worlds[0],True)
    assert all(observation(b,True)==view for b in worlds)
    model=dict(scale=[1.]*len(FEATURES),coefficients=[0.]*len(FEATURES))
    r=Reader(True,rates)
    r.accept(view)
    hist=Counter(b.king(False) for b in worlds)
    row=r.features(hist)
    assert np.allclose(predict(row,model),[1/3,2/3])
    assert np.allclose(solve_weights(worlds,row,model,True),[1,1,1])
    model["coefficients"][FEATURES.index("home")]=2.
    weights=solve_weights(worlds,row,model,True)
    assert weights[0]>1 and weights[2]==weights[1] and np.isclose(sum(weights),3.)
    assert np.allclose(solve_weights(worlds[::-1],row,model,True),weights[::-1])
    restricted=controls(row)["restricted"]
    assert restricted=={chess.E8:1.,chess.G8:0.}
    solo=r.features(Counter({chess.G8:1}))
    assert predict(solo,model).tolist()==[1.]
    assert controls(solo)["restricted"]=={chess.G8:1.}
    return dict(uniformRecovered=True,meanOne=True,orderInvariant=True,singleton=True,zeroPriorHandled=True)
