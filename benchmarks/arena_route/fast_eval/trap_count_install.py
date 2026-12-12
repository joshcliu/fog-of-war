"""Worker fast68: in the opening the king check also counts boards.

  python trap_count_install.py WORKER_DIR [--check]

Applied after trap_install.py (fast67).

Why. Replayed on the lines that beat v11 (`runs/v12-trap2`, 6 copies a line, 2026-12-05): fast67's opening caution
keeps the king on the retake after line b (6 of 6; v11 0 of 6), where the belief gives the covered e-file 3.2%.
On line q (the queen to e3 by d2) and on line a3 (2.c3 and 3.Qa4) it changes nothing: the true board is in the
belief with under 0.05% of the weight, because the move table rates two quiet unseen queen moves that low, so the
chance by weight reads 0.0%. By count the same boards are a few in a few hundred or thousand.

What. FOW_KING_OPENING_COUNT=c (default 0, off): in our own turns 1 to FOW_KING_OPENING the chance of losing the
king at once is the larger of the weight share and c times the plain share of compatible boards, as
FOW_KING_COUNT does for the whole game (and lost games when used for the whole game). Unset, the worker is fast67.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = []
BRAIN = [
    ('        const size_t king_trap_boards=size_t(setting("FOW_KING_TRAP_BOARDS",2000.));\n',
     '        const size_t king_trap_boards=size_t(setting("FOW_KING_TRAP_BOARDS",2000.));\n'
     '        const double king_open_count=setting("FOW_KING_OPENING_COUNT",0.);\n', 1),
    ('                    Vec counts;const double scan_until=std::max(now()+.01,std::min(deadline-.05,now()+.2));\n'
     '                    Vec whole=king_count>0.?bot->search->king_loss_both(bot->belief,scan_until,scanned,counts):bot->search->king_loss_shares(bot->belief,scan_until,scanned);\n'
     '                    const Vec weight_share=whole;\n'
     '                    if(counts.size()==whole.size())for(size_t a=0;a<whole.size();a++)whole[a]=std::max(whole[a],std::min(1.,king_count*counts[a]));\n',
     '                    Vec counts;const double scan_until=std::max(now()+.01,std::min(deadline-.05,now()+.2));\n'
     '                    const bool king_opening=king_open_turns>0.&&double(seq)<=king_open_turns;\n'
     '                    const double count_now=king_opening?std::max(king_count,king_open_count):king_count;\n'
     '                    Vec whole=count_now>0.?bot->search->king_loss_both(bot->belief,scan_until,scanned,counts):bot->search->king_loss_shares(bot->belief,scan_until,scanned);\n'
     '                    const Vec weight_share=whole;\n'
     '                    if(counts.size()==whole.size())for(size_t a=0;a<whole.size();a++)whole[a]=std::max(whole[a],std::min(1.,count_now*counts[a]));\n', 1),
    ('                    const bool king_opening=king_open_turns>0.&&double(seq)<=king_open_turns;\n'
     '                    const double aversion_now=', 
     '                    const double aversion_now=', 1),
]


def main():
    native = Path(sys.argv[1]) / 'native'
    check = '--check' in sys.argv
    bad, texts = 0, {}
    for name, edits in (('search.hpp', SEARCH), ('brain.cpp', BRAIN)):
        text = (native / name).read_text()
        for old, new, count in edits:
            if text.count(old) != count:
                bad += 1
                print(f'{name}: {text.count(old)} matches (wanted {count}) for {old[:80]!r}')
            text = text.replace(old, new)
        texts[name] = text
    if bad:
        sys.exit(f'{bad} edits do not apply; nothing written')
    if check:
        print('all edits apply')
        return
    for name, text in texts.items():
        (native / name).write_text(text)
    print('fast68 edits written')


if __name__ == '__main__':
    main()
