"""Worker fast66: the blind-attack share of fast65 rises with the game.

  python attack_ramp_install.py WORKER_DIR [--check]

Applied after attack_install.py (fast65).

Why. How often a side leaves its king under an attack it cannot see depends on how far the game has gone, in the
arena and against v11 alike. Arena, 20,200 positions under an unseen attack (40% or more of the moves leave the
king to unseen men): the king was left in 2.9% of those in the first 20 plies, 8.6% in plies 20 to 39, 23.0% in
40 to 59 and 26% after that. v11 in our study games, 1,133 unseen attacks made on it: 1% before ply 40, 9% in
plies 40 to 79, 23% after. Early on the attacked side still knows where our men are: its belief fits into the
boards it searches and it parries what it searches (v11 left the king 9% of the time when its belief was within
its searched boards, 22% up to four times that, 37% above 20,000 boards). A flat share credits early attacks
that almost never work.

What. FOW_MODEL_ATTACK_FROM=a and FOW_MODEL_ATTACK_FULL=b, in our own turn numbers (turn 1 is our first move).
The share used in a search is FOW_MODEL_ATTACK times 0 before turn a, rising in a straight line to 1 at turn b
(a step at a when b is not above a). Both unset (0): the share is flat and the worker is fast65.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = []
BRAIN = [
    ('        const double model_attack=std::min(1.,std::max(0.,setting("FOW_MODEL_ATTACK",0.)));',
     '        const double model_attack=std::min(1.,std::max(0.,setting("FOW_MODEL_ATTACK",0.)));\n'
     '        const double attack_from=setting("FOW_MODEL_ATTACK_FROM",0.),attack_full=setting("FOW_MODEL_ATTACK_FULL",0.);', 1),
    ('bot->search->model_mix=model_mix;bot->search->model_attack=model_attack;',
     'bot->search->model_mix=model_mix;\n'
     '                            bot->search->model_attack=model_attack*(double(seq)<attack_from?0.:attack_full>attack_from?std::min(1.,(double(seq)-attack_from)/(attack_full-attack_from)):1.);', 1),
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
    print('fast66 edits written')


if __name__ == '__main__':
    main()
