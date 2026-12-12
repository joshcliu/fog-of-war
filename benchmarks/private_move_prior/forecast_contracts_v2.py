"""Original contracts plus a deterministic aggregation-deadline regression."""
import json
from pathlib import Path
from unittest.mock import patch

from referee import FowBoard, observation
from research.move_prior import forecast as original
from research.move_prior.forecast_v2 import forecast
from benchmarks.private_move_prior import forecast_contracts as first


def run(binary, output):
    output = Path(output)
    with patch.object(first, 'forecast', forecast):
        result = first.run(binary, output)
    board = FowBoard('k7/1r6/8/8/8/8/8/7K b - - 0 1')
    query = original.Query(True, 1, observation(board, True), (board.fen(),), 'deadline-fixture')
    factory = original.defaultdict
    def controlled(call):
        elapsed = [0.]
        def aggregation(*args, **kwargs):
            # The enum/provider phase is on time; the aggregation phase uses
            # the remainder of the budget before the public return.
            elapsed[0] = 2.
            return factory(*args, **kwargs)
        with patch.object(original, 'defaultdict', aggregation):
            answer = call(query, dict(analytic=first.uniform), 1., clock=lambda: elapsed[0])
        return answer, elapsed[0]
    old, old_end = controlled(original.forecast)
    new, new_end = controlled(forecast)
    assert old['supported'] and old_end > 1
    assert not new['supported'] and new_end > 1 and new['states'] is None
    ordinary_old = original.forecast(query, dict(analytic=first.uniform), 1., clock=lambda: 0.)
    ordinary_new = forecast(query, dict(analytic=first.uniform), 1., clock=lambda: 0.)
    assert ordinary_old == ordinary_new
    evidence = dict(originalPublishedAfterAggregationDeadline=old['supported'],
        repairedPublishedAfterAggregationDeadline=new['supported'], repairedResult=new,
        normalForecastParity=True, syntheticOnly=True, learnedModelCalls=0)
    (output/'aggregation-deadline.json').write_text(json.dumps(evidence, indent=2)+'\n')
    result['checks'] += ['reproduce missing final aggregation check',
                         'reject completed forecast after aggregation deadline',
                         'unchanged ordinary forecast parity']
    result['contracts'] = len(result['checks'])
    result['aggregationDeadlineRepaired'] = True
    return result
