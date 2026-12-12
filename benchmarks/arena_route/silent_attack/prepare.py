#!/usr/bin/env python3
"""Build a copy of frozen v7 whose worker can seek unseen king attacks.

  prepare.py WORKSPACE     # expects WORKSPACE/v7-stock (verified frozen release) and this folder's header

The rule is off unless FOW_SILENT_ATTACK=<minimum share of compatible boards> is set, so one
binary serves both the treatment and its rebuild control.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
OLD_INCLUDE = '#include "adaptive.hpp"'
NEW_INCLUDE = OLD_INCLUDE + '\n#include "silent_attack.hpp"'
OLD_MODE = 'const char* mode=std::getenv("FOW_TACTICAL32");'
NEW_MODE = (OLD_MODE + '\n        const char* attack_text=std::getenv("FOW_SILENT_ATTACK");'
            '\n        const double attack_threshold=attack_text?std::stod(attack_text):-1.;'
            '\n        const char* attack_ev_text=std::getenv("FOW_ATTACK_VALUE");'
            '\n        const double attack_ev=attack_ev_text?std::stod(attack_ev_text):-2.;'
            '\n        const char* attack_loss_text=std::getenv("FOW_SILENT_ATTACK_EXTRA_LOSS");'
            '\n        const double attack_extra_loss=attack_loss_text?std::stod(attack_loss_text):0.;')
OLD_CATCH = '}catch(const Deadline&){bot->reset_search();}\n                }'
NEW_CATCH = OLD_CATCH + '''
                if(attack_ev>-1. && !empty && !prefix && choice!="-"){
                    auto found=attack_value(bot->belief.states,side,parse_move(choice),attack_ev,seq,
                                            std::max(now()+.02,std::min(deadline-.05,now()+.25)));
                    m.set("attackValue",found.best_value);m.set("attackBestShare",found.best_share);
                    m.set("attackBestHang",found.best_hang);m.set("attackSearchedShare",found.searched_share);
                    m.set("attackBoards",found.boards);m.flag("attackOverride",found.overridden);
                    m.set("ownRiskSearched",found.searched_loss);m.set("ownRiskLeast",found.least_loss);
                    m.set("ownRiskSafeMoves",found.safe_actions);m.set("legalMoves",found.actions);
                    if(found.overridden){m.text("attackSearched",choice);choice=uci(found.move);}
                }
                if(attack_threshold>=0 && !empty && !prefix && choice!="-"){
                    auto found=silent_attack(bot->belief.states,side,parse_move(choice),attack_threshold,attack_extra_loss,
                                             std::max(now()+.02,std::min(deadline-.05,now()+.25)));
                    m.set("attackBestShare",found.best_share);m.set("attackSearchedShare",found.searched_share);
                    m.set("attackBestLoss",found.best_loss);m.set("attackSearchedLoss",found.searched_loss);
                    m.set("attackBoards",found.boards);m.flag("attackOverride",found.overridden);
                    if(found.overridden){m.text("attackSearched",choice);choice=uci(found.move);}
                }'''


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    work = Path(sys.argv[1]).resolve()
    stock, target = work / 'v7-stock', work / (sys.argv[2] if len(sys.argv) > 2 else 'v7-attack')
    if target.exists():
        raise SystemExit(f'{target} already exists; refusing to overwrite')
    subprocess.run(['sha256sum', '--check', '--quiet', 'SHA256SUMS'], cwd=stock, check=True)
    shutil.copytree(stock, target)
    shutil.copy(HERE / 'silent_attack.hpp', target / 'native/silent_attack.hpp')
    source = target / 'native/brain.cpp'
    text = source.read_text()
    for old in (OLD_INCLUDE, OLD_MODE, OLD_CATCH):
        if text.count(old) != 1:
            raise SystemExit(f'Frozen source does not contain exactly one: {old!r}')
    source.write_text(text.replace(OLD_INCLUDE, NEW_INCLUDE).replace(OLD_MODE, NEW_MODE).replace(OLD_CATCH, NEW_CATCH))
    subprocess.run(['c++', '-O3', '-std=c++17', '-pthread', 'native/brain.cpp', '-o', 'bin/brain'],
                   cwd=target, check=True)
    record = dict(package=target.name, stockBrain=sha(stock / 'bin/brain'), brain=sha(target / 'bin/brain'),
                  source=sha(source), header=sha(target / 'native/silent_attack.hpp'))
    (work / f'{target.name}.prepared.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
