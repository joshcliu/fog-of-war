"""Isolated large-model build; existing clock controller, extra telemetry only."""
import difflib
from pathlib import Path
from modeled_belief_budget.build import patch as model_patch
from run_clock_smoke import replace_once

SUPPORT = Path(__file__).resolve().parent


def patch(output):
    snapshot = model_patch(output)
    path = snapshot / 'native/adaptive.hpp'
    before = text = path.read_text()
    text = replace_once(text, '        double available=turn_end-now();',
        '        double available=turn_end-now();\n'
        '        double breadth_estimate=construction_estimate;size_t breadth_target=0;')
    text = replace_once(text,
        '            search->min_worlds=std::min(options.worlds,size_t(std::max(1.,.4*available/construction_estimate)));',
        '            search->min_worlds=std::min(options.worlds,size_t(std::max(1.,.4*available/construction_estimate)));\n'
        '            breadth_target=search->min_worlds;')
    text = replace_once(text, '            last_metrics.flag("budgetModel",true);',
        '            last_metrics.set("clockWorldTarget",breadth_target);\n'
        '            last_metrics.set("breadthAvailableSeconds",available);\n'
        '            last_metrics.set("constructionEstimateSeconds",breadth_estimate);\n'
        '            last_metrics.flag("budgetModel",true);')
    path.write_text(text)
    with (output / 'candidate.patch').open('a') as handle:
        handle.writelines(difflib.unified_diff(before.splitlines(True), text.splitlines(True),
            fromfile='model/native/adaptive.hpp', tofile='breadth/native/adaptive.hpp'))
    return snapshot
