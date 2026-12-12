"""Verify the frozen recommendation and the separate private option that was played."""
from functools import partial
from unittest.mock import patch

from benchmarks.live_belief.study import audited_result
from benchmarks.misty_v1_opponents import match as wire
from benchmarks.misty_v1_opponents.decision_contract import audit_decision as native_decision
from benchmarks.strategic_options.match_review import replay_options
from benchmarks.strategic_options.policy import Options,safe_menu


def check_decision(row,view,side):
    option=row.get('strategicOption')
    if not option or row['move']==option['native']:
        return native_decision(row,view,side)
    assert option['move']==row['move'] and option['reason'] in ('changed','used followup')
    assert row['source']=='search' and not row['error'] or (row['source']=='search_checkpoint' and not row['error'])
    assert 0<=option['seconds']<.26 and option['slackAtStart']>0
    first=dict(row,move=option['native'])
    # Use the original guard audit on the move v5 actually approved.
    checked=native_decision(first,view,side)
    assert row['move'] in safe_menu(first),'option exceeded native king guard risk'
    return checked


def check_game(engine,replay,groups,game,specs,clock):
    from benchmarks.strategic_options.games import activation
    expect=game['arm']=='option'
    assert all(('strategicOption' in r)==expect for r in groups[0])
    assert all('strategicOption' not in r for r in groups[1])
    assert [len(g) for g in groups]==[sum(f['ply']%2==(0 if side=='white' else 1) for f in replay['frames'][:-1])
           for side in (game['color'],'black' if game['color']=='white' else 'white')]
    with patch.object(wire,'audit_decision',check_decision):
        result=audited_result(replay,groups,game,specs,clock)
    if expect:
        activation(groups[0],'option')
        result['verifiedOptions']=replay_options(engine,game,replay['frames'],groups[0],game)
    return result


def checker(folder,library=None):
    engine=Options(library or folder/'options.so',folder/'options-odds.json',folder/'options-head.json')
    return partial(check_game,engine)
