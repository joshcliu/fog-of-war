#!/usr/bin/env python3
"""Build a copy of frozen v7 with the root decision layer.

  prepare.py WORKSPACE [PACKAGE_NAME]     # expects WORKSPACE/v7-stock and this folder's header

Off unless FOW_LAYER=1. Scales: FOW_LAYER_KING, FOW_LAYER_ATTACK, FOW_LAYER_HANG, FOW_LAYER_GAP.
The search is unchanged except that it now publishes its value for every root move.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EDITS = {
    'native/search.hpp': [
        ('    double previous_value=infinity,hard_deadline=infinity,pmax=0.;',
         '    double previous_value=infinity,hard_deadline=infinity,pmax=0.;\n'
         '    std::vector<Move> root_actions;Vec root_values;size_t root_choice=0;'),
        ('m.fields["strategy"]=strategy.json();return {actual->actions.at(choice),m};',
         'root_actions=actual->actions;root_values=actual->utilities;root_choice=choice;\n'
         '        m.fields["strategy"]=strategy.json();return {actual->actions.at(choice),m};'),
    ],
    'native/brain.cpp': [
        ('#include "adaptive.hpp"', '#include "adaptive.hpp"\n#include "decision_layer.hpp"'),
        ('const char* mode=std::getenv("FOW_TACTICAL32");',
         'const char* mode=std::getenv("FOW_TACTICAL32");\n'
         '        auto setting=[](const char* name,double fallback){const char* text=std::getenv(name);return text?std::stod(text):fallback;};\n'
         '        LayerOptions layer;layer.enabled=setting("FOW_LAYER",0.)>0.;\n'
         '        layer.king_scale=setting("FOW_LAYER_KING",1.);layer.attack_scale=setting("FOW_LAYER_ATTACK",1.);\n'
         '        layer.hang_scale=setting("FOW_LAYER_HANG",1.);layer.gap=setting("FOW_LAYER_GAP",.02);\n'
         '        layer.expose_scale=setting("FOW_LAYER_EXPOSE",0.);'),
        ('}catch(const Deadline&){bot->reset_search();}\n                }',
         '}catch(const Deadline&){bot->reset_search();}\n                }\n'
         '                if(layer.enabled && !empty && !prefix && choice!="-" && !bot->search->root_actions.empty()){\n'
         '                    layer.sampled_belief=bot->belief.overflow_updates>0;\n'
         '                    auto found=decision_layer(bot->belief.states,side,bot->search->root_actions,bot->search->root_values,\n'
         '                                              bot->search->root_choice,seq,layer,\n'
         '                                              std::max(now()+.02,std::min(deadline-.05,now()+.25)));\n'
         '                    m.set("layerSearchedScore",found.searched_score);m.set("layerBestScore",found.best_score);\n'
         '                    m.set("layerSearchedValue",found.searched_value);m.set("layerBestValue",found.best_value);\n'
         '                    m.set("ownRiskSearched",found.searched_loss);m.set("ownRiskBest",found.best_loss);\n'
         '                    m.set("ownRiskLeast",found.least_loss);m.set("ownRiskSafeMoves",found.safe_actions);\n'
         '                    m.set("attackSearched",found.searched_attack);m.set("attackBest",found.best_attack);\n'
         '                    m.set("attackBestHang",found.best_hang);m.set("layerBoards",found.boards);\n'
         '                    m.set("exposureSearched",found.searched_exposure);m.set("exposureBest",found.best_exposure);\n'
         '                    m.set("layerValueSpread",found.value_spread);m.set("layerSearchedRank",found.searched_rank);\n'
         '                    m.set("layerDistinctValues",found.distinct_values);\n'
         '                    m.set("legalMoves",found.actions);m.flag("layerOverride",found.overridden);\n'
         '                    if(found.overridden){m.text("layerSearchedMove",choice);choice=uci(found.move);}\n'
         '                }'),
    ],
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    work = Path(sys.argv[1]).resolve()
    stock, target = work / 'v7-stock', work / (sys.argv[2] if len(sys.argv) > 2 else 'v7-layer')
    if target.exists():
        raise SystemExit(f'{target} already exists; refusing to overwrite')
    subprocess.run(['sha256sum', '--check', '--quiet', 'SHA256SUMS'], cwd=stock, check=True)
    shutil.copytree(stock, target)
    shutil.copy(HERE / 'decision_layer.hpp', target / 'native/decision_layer.hpp')
    for name, edits in EDITS.items():
        source = target / name
        text = source.read_text()
        for old, new in edits:
            if text.count(old) != 1:
                raise SystemExit(f'{name} does not contain exactly one: {old!r}')
            text = text.replace(old, new)
        source.write_text(text)
    subprocess.run(['c++', '-O3', '-std=c++17', '-pthread', 'native/brain.cpp', '-o', 'bin/brain'],
                   cwd=target, check=True)
    record = dict(package=target.name, stockBrain=sha(stock / 'bin/brain'), brain=sha(target / 'bin/brain'),
                  sources={name: sha(target / name) for name in EDITS}, header=sha(target / 'native/decision_layer.hpp'))
    (work / f'{target.name}.prepared.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
