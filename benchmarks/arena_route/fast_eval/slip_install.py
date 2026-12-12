"""Worker fast91: the unanswered check. An attack on the opponent's king that it cannot see keeps its chance of
going unanswered when the search looks past it (FOW_SLIP=1 with FOW_LEAF_SILENT=q).

  python slip_install.py WORKER_DIR [--check]

Applied after run_install.py (worker fast90). Edits search.hpp and brain.cpp; changes nothing unless FOW_SLIP is
set (FOW_LEAF_SILENT alone behaves as before).

Why (2026-12-10; analysis/blind_check_value.py on 414 saved arena replays and our studies). The arena ends a
game the moment a side leaves its king capturable, so an attack on the king from a man the opponent does not
see wins on the spot unless the reply happens to answer it. Such attacks go unanswered in 14 to 34% of cases
among the top twenty (at level material: Fogitos's 18 to 21%, Farsight's 37%; three or more ahead: 30 to 58%);
teams below the top ten answer only 45 to 78% of those they face. Games won that way per 100: Farsight 36,
Greek Gift 30 to 32, Foggy Fischer v19 and Magnus RLsen 24, Fogitos 18; given per game 1.0 to 1.3 by the top
five, 0.6 to 0.7 by us. Against our own family the same attacks are answered more often (unanswered 18%; 9% at
level material), which is why credits for them read flat or worse here.
The search cannot see this value: its opponent replies knowing where our men are and always answers. The old
credit FOW_LEAF_SILENT=q added q of the way to a won game to the LEAF after our attacking move; once the search
expanded that node the credit was gone (the opponent's replies were valued without it), so a move's worth
depended on whether its node had been looked at, and the least examined attacks looked best.

What. A node where the opponent is to move with its king under an attack it cannot see carries slip=q. The
solver's value of such a node, expanded or not, is q + (1 - q) * (value of the opponent's replies): with chance
q the reply does not answer the attack and the game is ours. The opponent's own regrets are unchanged (when it
does answer, it answers as before). Metric slipNodes: such nodes made so far in the game.
The chance grows with the game, as the arena's does (sides leave the king under an attack they cannot see in 3%
of cases in the first 20 plies, 9% in plies 20 to 39, 23 to 26% after; measured for fast66): with FOW_SLIP the
q in force is FOW_LEAF_SILENT times 0 up to our move FOW_SLIP_FROM (8), rising in a straight line to 1 at our
move FOW_SLIP_FULL (24). So the opening is searched as without the term.
Not the first attempt at this value: FOW_MODEL_ATTACK (fast65/66) let the tree's opponent play the fitted move
model where it is attacked blind (about a quarter of such attacks unanswered after ply 40) and lost 15 points
against our own family, which answers them twice as often as the arena does. This form states the chance as
one number that can be set to the opponent pool, and leaves the opponent's other play alone.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = [
    ("    float mix=0.f;                 // share of the opponent's play taken from the model at this node\n",
     "    float mix=0.f;                 // share of the opponent's play taken from the model at this node\n"
     "    float slip=0.f;                // fast91: chance that the opponent, to move here under an attack on its king it cannot see, does not answer it\n", 1),
    ("        if(p>0)result+=p*value_visit(node->children[i],deadline,visited);\n    }\n    return result;\n",
     "        if(p>0)result+=p*value_visit(node->children[i],deadline,visited);\n    }\n"
     "    return node->slip>0.f?node->slip+(1.-node->slip)*result:result;   // fast91\n", 1),
    ("            return dot(p,action_values);\n",
     "            {const double held=dot(p,action_values);return node->slip>0.f?node->slip+(1.-node->slip)*held:held;}   // fast91\n", 1),
    ("            if(pa>0)result+=pa*descend(node->children[a],reach*pa);\n        }\n        return result;\n",
     "            if(pa>0)result+=pa*descend(node->children[a],reach*pa);\n        }\n"
     "        return node->slip>0.f?node->slip+(1.-node->slip)*result:result;   // fast91\n", 1),
    ("    double leaf_silent=0.;double gadget_kl=0.;\n",
     "    double leaf_silent=0.;double gadget_kl=0.;\n"
     "    bool slip_on=false;std::atomic<size_t> slip_made{0};   // fast91: the unanswered check keeps its chance in expanded nodes\n", 1),
    ("leaf_silent=o.leaf_silent;", "leaf_silent=o.leaf_silent;slip_on=o.slip_on;", 1),
    ("                if(leaf_silent>0.&&node->board.turn==me&&silent_attack_on(boards[i],!me))leaf=std::min(.999,leaf+leaf_silent*(1.-leaf));\n",
     "                if(leaf_silent>0.&&node->board.turn==me&&silent_attack_on(boards[i],!me)){leaf=std::min(.999,leaf+leaf_silent*(1.-leaf));"
     "if(slip_on){children[i]->slip=float(leaf_silent);slip_made.fetch_add(1,std::memory_order_relaxed);}}\n", 1),
    ("                if(leaf_silent>0.&&node->board.turn==me&&silent_attack_on(item.boards[i],!me))worth=std::min(.999,worth+leaf_silent*(1.-worth));\n",
     "                if(leaf_silent>0.&&node->board.turn==me&&silent_attack_on(item.boards[i],!me)){worth=std::min(.999,worth+leaf_silent*(1.-worth));"
     "if(slip_on){children[i]->slip=float(leaf_silent);slip_made.fetch_add(1,std::memory_order_relaxed);}}\n", 1),
    ('        m.set("frontierOpen",frontier_open);m.set("frontierExpanded",frontier_done.load());\n',
     '        m.set("frontierOpen",frontier_open);m.set("frontierExpanded",frontier_done.load());\n'
     '        if(slip_on)m.set("slipNodes",slip_made.load());\n', 1),
]

BRAIN = [
    ('        const double leaf_silent=setting("FOW_LEAF_SILENT",0.);\n',
     '        const double leaf_silent=setting("FOW_LEAF_SILENT",0.);\n'
     '        // fast91 (fast_eval/slip_install.py): with FOW_SLIP=1 a node where the opponent must answer an attack on its\n'
     '        // king that it cannot see is worth FOW_LEAF_SILENT of a won game plus the rest of its replies, expanded or not.\n'
     '        // The chance rises with the game: none before our move FOW_SLIP_FROM (8), all of it from FOW_SLIP_FULL (24).\n'
     '        const bool slip_on=setting("FOW_SLIP",0.)>0.;\n'
     '        const double slip_from=setting("FOW_SLIP_FROM",8.),slip_full=setting("FOW_SLIP_FULL",24.);\n', 1),
    ('bot->search->leaf_silent=leaf_silent;',
     'bot->search->leaf_silent=slip_on?leaf_silent*std::max(0.,std::min(1.,(double(seq)-slip_from)/std::max(1.,slip_full-slip_from))):leaf_silent;'
     'bot->search->slip_on=slip_on;', 1),
]


def apply(path, edits):
    text = path.read_text()
    bad = 0
    for old, new, count in edits:
        if text.count(old) != count:
            bad += 1
            print(f'{path.name}: {text.count(old)} matches (wanted {count}) for {old[:90]!r}')
        text = text.replace(old, new)
    return text, bad


def main():
    native = Path(sys.argv[1]) / 'native'
    check = '--check' in sys.argv
    search, bad1 = apply(native / 'search.hpp', SEARCH)
    brain, bad2 = apply(native / 'brain.cpp', BRAIN)
    if bad1 + bad2:
        sys.exit(f'{bad1 + bad2} edits do not apply; nothing written')
    if check:
        print('all edits apply')
        return
    (native / 'search.hpp').write_text(search)
    (native / 'brain.cpp').write_text(brain)
    print('fast91 slip edits written')


if __name__ == '__main__':
    main()
