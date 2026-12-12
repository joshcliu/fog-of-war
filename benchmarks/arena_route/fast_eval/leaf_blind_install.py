"""Worker fast77: inside the search, a reply that attacks our king from a square we cannot see is charged.

  python leaf_blind_install.py WORKER_DIR [--check]

Applied after piece_promo_install.py (fast76). Edits search.hpp and brain.cpp; changes nothing unless
FOW_LEAF_BLIND is set.

Why. Against Greek Gift (22 saved arena games, 2026-12-07) we face an attack on our king from an unseen man 3.0
times per 100 turns (1.26 over all our games) and lose the king to 18% of them; six of the 20 lost games end
that way. The search does not know this is dangerous. It is about two plies deep (our move, their reply), and
the engine values the position after their reply with the whole board in sight: a check is a check, the king
steps aside, nothing is lost. At the board we will not know the king is attacked, because the attacker stands
where none of our men looks. The king check and the trap exposure (trap_install.py) price this at the root for
the move about to be played; inside the tree nothing does, so the search has no reason to keep lines to the
king closed or watched two plies ahead. Greek Gift's talk reports a fog correction to the leaf value as worth
+27 Elo at 0.5 s a move and nothing at 2 s, where their search is deep enough to see it; ours is the shallow
case. The attack side of the same idea is FOW_LEAF_SILENT (fast40s, prepare.py).

What. FOW_LEAF_BLIND=d (0 off, the default). When the opponent's node is expanded, every reply after which our
king is attacked by enemy men none of which stands on a square we see (Search::silent_attack_on, the test the
trap exposure uses) has its value, read from our side, moved the share d of the way to a lost game:
value - d * (1 + value). In arena games the defender loses at once to about a quarter of such attacks, so 0.25
is the value that states the risk as it is. Both expansion paths (the direct one and the batched one) apply it.
Terminal positions are untouched.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = [
    ('    double leaf_silent=0.;double gadget_kl=0.;',
     '    double leaf_silent=0.;double gadget_kl=0.;\n'
     '    double leaf_blind=0.;   // fast77: charge for a reply that attacks our king unseen (see fast_eval/leaf_blind_install.py)', 1),
    ('leaf_silent=o.leaf_silent;gadget_kl=o.gadget_kl;',
     'leaf_silent=o.leaf_silent;gadget_kl=o.gadget_kl;leaf_blind=o.leaf_blind;', 1),
    ('                if(leaf_silent>0.&&node->board.turn==me&&silent_attack_on(boards[i],!me))leaf=std::min(.999,leaf+leaf_silent*(1.-leaf));\n',
     '                if(leaf_silent>0.&&node->board.turn==me&&silent_attack_on(boards[i],!me))leaf=std::min(.999,leaf+leaf_silent*(1.-leaf));\n'
     '                if(leaf_blind>0.&&node->board.turn!=me&&silent_attack_on(boards[i],me))leaf=std::max(-.999,leaf-leaf_blind*(1.+leaf));\n', 1),
    ('                if(leaf_silent>0.&&node->board.turn==me&&silent_attack_on(item.boards[i],!me))worth=std::min(.999,worth+leaf_silent*(1.-worth));\n',
     '                if(leaf_silent>0.&&node->board.turn==me&&silent_attack_on(item.boards[i],!me))worth=std::min(.999,worth+leaf_silent*(1.-worth));\n'
     '                if(leaf_blind>0.&&node->board.turn!=me&&silent_attack_on(item.boards[i],me))worth=std::max(-.999,worth-leaf_blind*(1.+worth));\n', 1),
]
BRAIN = [
    ('        const double leaf_silent=setting("FOW_LEAF_SILENT",0.);\n',
     '        const double leaf_silent=setting("FOW_LEAF_SILENT",0.);\n'
     '        // FOW_LEAF_BLIND=d: in the tree, a reply that attacks our king from a square we cannot see costs the share d of the\n'
     '        // way to a lost game (see fast_eval/leaf_blind_install.py). 0 off.\n'
     '        const double leaf_blind=setting("FOW_LEAF_BLIND",0.);\n', 1),
    ('bot->search->leaf_silent=leaf_silent;', 'bot->search->leaf_silent=leaf_silent;bot->search->leaf_blind=leaf_blind;', 1),
]


def main():
    native = Path(sys.argv[1]) / 'native'
    check = '--check' in sys.argv
    out = {}
    bad = 0
    for name, edits in (('search.hpp', SEARCH), ('brain.cpp', BRAIN)):
        text = (native / name).read_text()
        for old, new, count in edits:
            if text.count(old) != count:
                bad += 1
                print(f'{name}: {text.count(old)} matches (wanted {count}) for {old[:80]!r}')
            text = text.replace(old, new)
        out[name] = text
    if bad:
        sys.exit(f'{bad} edits do not apply; nothing written')
    if check:
        print('all edits apply')
        return
    for name, text in out.items():
        (native / name).write_text(text)
    print('fast77 edits written')


if __name__ == '__main__':
    main()
