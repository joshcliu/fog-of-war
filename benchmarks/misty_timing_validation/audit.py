"""Timing-aware five-opponent validation, separate from frozen older audits."""
import math

from benchmarks.misty_idle_budget.match import audit_idle
from benchmarks.misty_soft_selection.startup_contract import audit_startup
from benchmarks.misty_time_allocation.audit import expected_budget
from benchmarks.misty_v1_opponents.decision_contract import audit_decision
from benchmarks.misty_validation.contracts import KINDS
from benchmarks.three_bot_comparison.match import audit_completeness

PROFILES=('conservative','moderate','aggressive')
REQUIRED=('--bounded','--king-guard','--deadline-contract','--coalesced-kluss',
          '--resolve-throughout','--idle-belief-budget')


def timing_profile(spec):
    if spec['kind'] not in KINDS: raise ValueError('Unknown bot kind')
    flags=spec['flags']
    if '--timing-profile' not in flags: return None
    if spec['kind']!='bounded-misty' or flags.count('--timing-profile')!=1:
        raise ValueError('Timing requires one explicit bounded-Misty profile')
    index=flags.index('--timing-profile')
    if index+1>=len(flags) or flags[index+1] not in PROFILES:
        raise ValueError('Unknown timing profile')
    profile=flags[index+1]
    if spec['adapter']!='benchmarks/misty_time_allocation/adapter.py' or flags!=[*REQUIRED,'--timing-profile',profile]:
        raise ValueError('Timing validation requires the unchanged timing-only identity')
    return profile


def audit_game(replay,rows_by_side,specs_by_side,clock_spec):
    assert set(rows_by_side)==set(specs_by_side)=={'white','black'}
    profiles={side:timing_profile(spec) for side,spec in specs_by_side.items()}
    # This validator is for timing-only descendants and frozen roster opponents.
    assert not any('--early-king-guard' in spec['flags'] for spec in specs_by_side.values())
    assert not replay.get('failedSide') and replay['result'] in ('1-0','0-1','1/2-1/2')
    assert not replay.get('warnings') and not replay['protocol'].get('truncated')
    assert replay['timeControl']==dict(baseSeconds=clock_spec['base'],incrementSeconds=clock_spec['increment'])
    frames=replay['frames'];assert [f['ply'] for f in frames]==list(range(len(frames)))
    assert not audit_completeness(replay,rows_by_side)
    startup=audit_startup(replay);wire={}
    for event in replay['protocol']['events']:
        if event['direction']!='input':continue
        text=event['text']
        if len(text)==64 and set(text)<=set('?-PNBRQKpnbrqk'):
            assert text==frames[event['ply']][event['side']];continue
        try: value=float(text)
        except ValueError:continue
        assert math.isfinite(value) and value>0
        key=(event['side'],event['ply']);assert key not in wire;wire[key]=value
    for ply,(before,after) in enumerate(zip(frames,frames[1:])):
        actor=ply%2
        assert min(after['clocks'])>0
        assert abs(before['clocks'][1-actor]-after['clocks'][1-actor])<1e-6
        assert before['clocks'][actor]+clock_spec['increment']-after['clocks'][actor]>=-2e-6
    report={}
    for side,rows in rows_by_side.items():
        spec=specs_by_side[side];bounded=spec['kind']=='bounded-misty';profile=profiles[side]
        plies=list(range(0 if side=='white' else 1,len(frames)-1,2));assert len(rows)==len(plies)
        info=dict(decisions=len(rows),emergencies=0,fallbacks=0,idleActivations=0,idleRecoveries=0,
                  profile=profile,seconds=0.)
        for ply,row in zip(plies,rows):
            clock=wire[side,ply];before,after=frames[ply],frames[ply+1]
            charged=before['clocks'][ply%2]+clock_spec['increment']-after['clocks'][ply%2]
            assert row['move']==after['move'] and 0<=row['decisionSeconds']<=charged+.002
            assert abs(row['inputClockSeconds' if bounded else 'clockAtPrompt']-clock)<2e-6
            if bounded:
                budget=expected_budget(clock,clock_spec['increment'],profile)
                assert abs(row['budgetSeconds']-budget)<1e-9 and row['decisionSeconds']<=budget+.1
                assert 0<row['virtualBytes']<6*1024**3 and row['treeNodes']<=8192
                assert row['snapshot']['endpoint']==row['endpoint']==row['ply']==ply
                assert row['snapshot']['digest']==row['digest']
                assert row['uci']['restarts']==row['uci']['hardKills']==0
                if profile is None:assert 'timingProfile' not in row
                else:
                    meta=row['timingProfile'];assert meta['name']==profile
                    assert abs(meta['targetBudgetSeconds']-budget)<1e-9
                    assert abs(meta['originalBudgetSeconds']-expected_budget(clock,clock_spec['increment'],None))<1e-9
                audit_decision(row,before[side],side)
                info['emergencies']+=int(row['source']=='emergency')
                if '--idle-belief-budget' in spec['flags']:
                    active,recovered=audit_idle(row)
                    info['idleActivations']+=active;info['idleRecoveries']+=recovered
            else:
                assert 'timingProfile' not in row
                info['fallbacks']+=bool(row.get('fallback'))
            info['seconds']+=row['decisionSeconds']
        report[side]=info
    return dict(passed=True,startup=startup,sides=report)
