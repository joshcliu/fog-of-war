"""Read-only V2 game audit, including both repaired publication flags."""
import argparse
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compiled_reach import review_native_policy_matches as prior
from benchmarks.compiled_reach.native_policy_matches_v2 import activation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import save,sha


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True); parser.add_argument('--partial',action='store_true')
    args = parser.parse_args()
    with compute_slot('independent repaired native-policy game audit'), patch.object(prior,'activation',activation):
        result = prior.review(args.plan.resolve(),args.partial)
        result['pins'][str(Path(__file__).relative_to(ROOT))] = sha(Path(__file__))
        save(args.output,result)
        print(json.dumps({k:result[k] for k in ('passed','complete','games','normalGames','scores')}))
