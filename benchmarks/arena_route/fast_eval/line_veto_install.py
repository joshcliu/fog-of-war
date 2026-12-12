"""Worker fast69: the king check also reads a move the wrapper proposes (an opening line's next move).

  python line_veto_install.py WORKER_DIR [--check]

Applied after trap_count_install.py (fast68).

Why. The wrapper of v12-rc3 and v12-rc4 plays a line's scripted move in place of the search's move without
asking the worker anything. In `runs/v12rc4-against-rc3` (2026-12-05) line q lost ten games in ten in seven
plies to an opponent playing ...c5, ...e6, ...Qa5: 1.d4 c5 2.Qd2 e6 3.Qe3 Qa5 4.c4, the scripted fourth move
with the king in a check it could not see, which the worker's own king check would not have played. Farsight
and Ex Republics play that queen sortie as Black in the arena.

What. The turn line's third field, until now "-" or a forced move (laboratory replays), may be "?" followed by a
move: a proposal. The turn is searched as usual and the worker's own choice is unchanged; the king check adds to
its metrics, when the proposed move is among the root moves and the belief was scanned:

  lineRisk       the chance of losing the king at once after the proposed move, read as the king check reads
                 its own moves this turn (whole belief by weight; in the opening turns the larger of that and
                 FOW_KING_OPENING_COUNT times the plain share of boards; plus FOW_KING_TRAP times the move's
                 trap exposure, measured for it)
  lineRiskLeast  the smallest such chance over all root moves
  lineRiskWhole, lineRiskCount, lineTrap   its parts

lineUnknown is set when the move is not among the root moves. The wrapper decides (FOW_LINE_VETO): it plays the
proposal only when lineRisk exceeds lineRiskLeast by less than its tolerance. Without a proposal nothing changes,
and a wrapper that never sends one gets fast68.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

BRAIN = [
    ('            if(!(in>>seq>>actual>>forced>>bank>>deadline>>count)||count>2)throw std::runtime_error("bad turn");\n',
     '            if(!(in>>seq>>actual>>forced>>bank>>deadline>>count)||count>2)throw std::runtime_error("bad turn");\n'
     '            // "?move": a move the wrapper proposes (line_veto_install.py); the king check reports its risk.\n'
     '            std::string proposal;if(forced.size()>1&&forced[0]==\'?\'){proposal=forced.substr(1);forced="-";}\n', 1),
    ('                        if(replace){m.text("kingSearchedMove",choice);choice=uci(actions[best]);}\n',
     '                        if(replace){m.text("kingSearchedMove",choice);choice=uci(actions[best]);}\n'
     '                        if(!proposal.empty()){\n'
     '                            size_t p=actions.size();\n'
     '                            for(size_t a=0;a<actions.size();a++)if(uci(actions[a])==proposal){p=a;break;}\n'
     '                            if(p<actions.size()){\n'
     '                                if(king_opening&&king_trap>0.&&p!=bot->search->root_choice){\n'
     '                                    size_t ignored=0;const double until=std::max(now()+.01,std::min(deadline-.05,now()+.1));\n'
     '                                    const Vec measured=bot->search->trap_exposure(bot->belief,std::vector<size_t>{p},king_trap_boards,until,ignored);\n'
     '                                    if(measured[p]>=0.)trap[p]=measured[p];\n'
     '                                }\n'
     '                                double safest=1.;for(size_t a=0;a<actions.size();a++)safest=std::min(safest,risk(a));\n'
     '                                m.set("lineRisk",risk(p));m.set("lineRiskLeast",safest);m.set("lineRiskWhole",whole[p]);m.set("lineTrap",trap[p]);\n'
     '                                if(counts.size()==whole.size())m.set("lineRiskCount",counts[p]);\n'
     '                            }else m.flag("lineUnknown",true);\n'
     '                        }\n', 1),
]


def main():
    native = Path(sys.argv[1]) / 'native'
    check = '--check' in sys.argv
    bad = 0
    text = (native / 'brain.cpp').read_text()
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
    print('fast69 edits written')


if __name__ == '__main__':
    main()
