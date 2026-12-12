"""Retain the terminal fixture and exercise both schedules from the opening position."""
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v8_reveal_timing import study


def qualify(plan, dest):
    forks = study.forks
    parent = study.previous.base.parent
    case = parent.example(plan)
    brain = ROOT / plan["output"] / "brain"
    def playback(binary):
        with ExitStack() as scope:
            return forks.replay_private_prefix(plan, case, binary, 4, scope)[2]
    reference = playback(ROOT / plan["frozenExperiment"] / "brain")
    assert reference == playback(ROOT / plan["baseLaboratory"] / "brain") == playback(brain)
    with ExitStack() as scope:
        game, seats, rows = forks.replay_private_prefix(plan, case, brain, 4, scope)
        native = rows[-1]["choice"]
        assert native == "f6e5"
        parent.compare(game, seats, dict(native=native, defense=native), plan["qualificationSeed"], dest, True)
        terminal = study.compare(plan, game, seats, native, plan["qualificationSeed"] + 1, dest, True)
    assert not terminal["enrolled"] and terminal["outcome"]["reason"] == "King capturable"
    # The first position of this same transcript guarantees both sides can move.
    first_move = case["prefix"][1]["move"]
    opening = dict(case, side="white", prefix=case["prefix"][:1], ply=0, native=first_move,
                   expert=first_move, postDecisionClocks=case["prefix"][1]["clocks"])
    with ExitStack() as scope:
        game, seats, rows = forks.replay_private_prefix(plan, opening, brain, 4, scope)
        live_pair = study.compare(plan, game, seats, rows[-1]["choice"], plan["qualificationSeed"] + 1, dest, True)
    assert live_pair["enrolled"] and live_pair["expansionsOnObservedHistory"]["after"] > 0
    return dict(releaseParity=True, blindCloneParity=True, sharedTerminal=terminal["outcome"],
                pairedPrefix=True, work=live_pair["probes"])


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = study.forks.read(path)
    out = ROOT / plan["output"]
    if len(sys.argv) == 2:
        with (study.forks.compute_slot(plan["id"]), patch.object(study.batch, "__file__", __file__),
              patch.object(study.batch.method, "build", study.build.build),
              patch.object(study.batch, "summarize", study.summarize),
              patch.object(study.shared.bounded, "run_logged", study.previous.lanes.run_logged)):
            study.batch.run(plan, path, out)
    else:
        study.previous.base.parent.configure(plan)
        stage, index = sys.argv[2], int(sys.argv[3])
        dest = out / stage / str(index)
        if stage == "qualification":
            receipt = qualify(plan, dest)
        else:
            assert stage == "forks"
            with patch.object(study.previous, "compare", study.compare):
                receipt = study.previous.origin(plan, index, dest)
        study.shared.save(dest / "receipt.json", receipt)

