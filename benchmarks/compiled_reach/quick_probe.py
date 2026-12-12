"""Private-history regression at the short clock which exposed unsafe scheduling."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.submission_composition.study import read, save


if __name__ == '__main__':
    path, arm, case, output = sys.argv[1:]
    plan = read(Path(path))
    sys.path.insert(0, str(ROOT / plan['work'] / 'source/src'))
    import fow_bounded as bounded
    bounded.ENABLE_QUICK_STANDBY = arm.startswith('quick-')
    from benchmarks.misty_catastrophe_shortcircuit import policy
    parent = policy.Controller
    class Controller(parent):
        def play(self, observations, clock, increment):
            return super().play(observations, clock, plan['probeIncrement'])
    policy.Controller = Controller
    from benchmarks.compiled_reach.growth_probe import decision
    result = decision(plan, arm.split('-')[-1], Path(case))
    result['quickStandby'] = bounded.ENABLE_QUICK_STANDBY
    save(Path(output), result)
