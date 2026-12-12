"""Worker fast78: the deep check runs only where it can cover the belief.

  python deep_gate_install.py WORKER_DIR [--check]

Applied after leaf_blind_install.py (fast77). Edits brain.cpp only; changes nothing unless FOW_DEEP_MAX or
FOW_DEEP_BANK is set (and nothing at all unless FOW_DEEP_DEPTH is, as before).

Why. The deep check (fast47, FOW_DEEP_DEPTH: after the search, the chosen move and the next few are searched by
the engine to a fixed depth on the heaviest boards, as if both sides saw everything) lost 11 points in its one
test (2026-11-29, 32 heaviest boards on every turn): on a belief of thousands of boards the 32 heaviest are not
the position. The turn bench (2026-12-07, the positions our lost arena games turned on) shows where the search's
two plies cost most: 18 of the 74 turning positions have 128 boards or fewer, the true board is in the belief
and searched in 17 of them, and the bot gives away 0.84 a move there (0.055 on ordinary positions of that
size). With three, ten or thirty boards a fixed-depth engine search of every candidate on every board is cheap
and is the whole position.

What.
  FOW_DEEP_MAX=n   (0, the default: no gate) the deep check runs only when the belief has at most n boards.
  FOW_DEEP_BANK=s  (0) and only with at least s seconds left on our clock when the search has ended.
With FOW_DEEP_MAX above 0 a candidate that leaves our king to be taken at once on a board counts as lost on
that board (-1) without asking the engine, which was handed that position before although it is not one of its
game (the side not to move stands in check).

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

BRAIN = [
    ('        const int deep_depth=int(setting("FOW_DEEP_DEPTH",0.));\n',
     '        const int deep_depth=int(setting("FOW_DEEP_DEPTH",0.));\n'
     '        // fast78 (fast_eval/deep_gate_install.py). FOW_DEEP_MAX=n: only when the belief has at most n boards (0: every turn).\n'
     '        // FOW_DEEP_BANK=s: only with at least s seconds left on the clock.\n'
     '        const size_t deep_max=size_t(setting("FOW_DEEP_MAX",0.));const double deep_bank=setting("FOW_DEEP_BANK",0.);\n', 1),
    ('                if(deep_depth>0 && !empty && !prefix && choice!="-" && bot->search->root_actions.size()>1\n',
     '                if(deep_depth>0 && (deep_max==0||bot->belief.states.size()<=deep_max) && (deep_bank<=0.||bank-(now()-started)>=deep_bank)\n'
     '                   && !empty && !prefix && choice!="-" && bot->search->root_actions.size()>1\n', 1),
    ('                            const State& s=states[boards[b]];\n'
     '                            for(size_t k=0;k<picks.size();k++){\n',
     '                            const State& s=states[boards[b]];\n'
     '                            policy::KingWatch deep_watch(s,side);\n'
     '                            for(size_t k=0;k<picks.size();k++){\n', 1),
    ('                                if(!(cell.child.pieces[5]&cell.child.colors[!side])){cell.result=1.;cell.known=true;continue;}\n',
     '                                if(!(cell.child.pieces[5]&cell.child.colors[!side])){cell.result=1.;cell.known=true;continue;}\n'
     '                                if(deep_max>0&&policy::king_falls(s,deep_watch,wanted,side)){cell.result=-1.;cell.known=true;continue;}   // our king can be taken at once\n', 1),
]


def main():
    native = Path(sys.argv[1]) / 'native'
    check = '--check' in sys.argv
    text = (native / 'brain.cpp').read_text()
    bad = 0
    for old, new, count in BRAIN:
        if text.count(old) != count:
            bad += 1
            print(f'brain.cpp: {text.count(old)} matches (wanted {count}) for {old[:80]!r}')
        text = text.replace(old, new)
    if bad:
        sys.exit(f'{bad} edits do not apply; nothing written')
    if check:
        print('all edits apply')
        return
    (native / 'brain.cpp').write_text(text)
    print('fast78 edits written')


if __name__ == '__main__':
    main()
