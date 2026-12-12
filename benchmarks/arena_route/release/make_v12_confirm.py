#!/usr/bin/env python3
"""Write the confirmation plans for a v12 release candidate.

  python make_v12_confirm.py RC FIRST_SEED 'ENV_JSON' "WHY" ['BACK_JSON' ["EXTRA READING" ["EXTRA LIMITS"]]]
      e.g.  v12-rc1 2780000001 '{"FOW_GADGET_KL": "0.3"}' "arm K30 of ..."

BACK_JSON, if given, is the environment of arm V11 (what sets the package back to submitted v11's play) in place
of the v12 worker options below; the two extra texts are appended to every plan's reading and limits.

RC is the packaged candidate on the host (release/RC), whose defaults already hold ENV_JSON on top of submitted
v11's settings. Four plans are written next to this file:

  plan_RC_confirm_v11.json   400 games against submitted v11 (release/v11-rc12c): arm RC as packaged.
  plan_RC_check_v10.json     against v10 (release/v10-rc19), 200 games an arm on shared seeds: arm RC as packaged,
  plan_RC_check_v9.json      and arm V11, the same package with every v12 option set back to v11's value, which
  plan_RC_check_v8.json      plays as submitted v11 does (v9 = release/v9-rc3, v8 = release/v8-rc2).

Seeds: the confirmation uses FIRST_SEED, the checks FIRST_SEED + 2,000,000 * k (k = 1, 2, 3); each plan's
opponent seeds are its candidate seeds + 1,000,000, as in every study here.
"""
import json
import sys
from pathlib import Path

HOST = '/mnt/md0/jcliu/fow-arena-route'
BACK_TO_V11 = {'FOW_POSTERIOR_ROOTS': 'off', 'FOW_GADGET_KL': '0', 'FOW_WEIGHT_TOP': '96', 'FOW_ROOTS_EVEN': '0', 'FOW_MODEL_MIX': '0',
               'FOW_MODEL_ATTACK': '0', 'FOW_MODEL_ATTACK_FROM': '0', 'FOW_MODEL_ATTACK_FULL': '0', 'FOW_PIECE_CHECK': '0'}
OLD = {'v10': ('release/v10-rc19', 'Submitted v10 (v10-rc19).'), 'v9': ('release/v9-rc3', 'Submitted v9 (v9-rc3).'), 'v8': ('release/v8-rc2', 'Submitted v8 (v8-rc2).')}


def main():
    rc, first, env, why = sys.argv[1], int(sys.argv[2]), json.loads(sys.argv[3]), sys.argv[4]
    back = json.loads(sys.argv[5]) if len(sys.argv) > 5 else BACK_TO_V11
    more_reading = ' ' + sys.argv[6] if len(sys.argv) > 6 else ''
    more_limits = ' ' + sys.argv[7] if len(sys.argv) > 7 else ''
    here = Path(__file__).parent
    common = dict(
        registeredAt='2026-12-05', clock=[180, 2], python='/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python',
        resources='Lanes of two physical cores (four threads) shared by both bots on Sketch5, as in the arena.',
        scoring='Win 1, draw 0.5, loss 0 from the candidate\'s side. Failures during play, including time forfeits, count as losses for the failing side. '
                'Start failures are replayed up to three attempts.',
        seeds='Pair p uses candidate seed firstSeed+p and opponent seed firstSeed+1000000+p in both colors and in every arm. Natural starts. Fresh seeds, used in no earlier study.',
        candidatePackage=f'{HOST}/release/{rc}')
    setting = ', '.join(f'{k}={v}' for k, v in env.items())
    confirm = dict(common)
    confirm.update(
        id=f'arena-route-{rc}-confirm-v11-2026-12-05-v1',
        question=f'Does {rc} score 70% or more against submitted v11 (rc12c) over 400 games?',
        rationale=why,
        intervention=f'release/{rc} as packaged: submitted v11\'s settings plus {setting}. One arm, RC, with no setting from the environment.',
        arms={'RC': {'env': {}}}, opponent='Submitted v11: release candidate v11-rc12c.', opponentPackage=f'{HOST}/release/v11-rc12c',
        pairsPerArm=200, firstSeed=first, stoppingRule='Play all 400 games.',
        reading='Points with a paired bootstrap interval, W-D-L, failures and time forfeits, final clocks, peak memory; both sides with study_sides.py.' + more_reading,
        selection='The goal\'s bar: 70% or more of the points, no failure of the candidate. Whatever the score, it is reported as measured; the screen that '
                  'chose this candidate is not pooled into it.',
        limits='400 games resolve about five points either way. The opponent is our own previous build; the checks against v10, v9 and v8 say whether the gain is general.' + more_limits)
    (here / f'plan_{rc.replace("-", "")}_confirm_v11.json').write_text(json.dumps(confirm, indent=1))
    for k, (name, (package, label)) in enumerate(OLD.items(), 1):
        check = dict(common)
        check.update(
            id=f'arena-route-{rc}-check-{name}-2026-12-05-v1',
            question=f'Is {rc} at least as good as submitted v11 against {name}?',
            rationale=why + ' A gain against our own previous build has before now failed to carry to other opponents; each older version is played by the '
                            'candidate and by v11\'s settings on the same seeds.',
            intervention=f'release/{rc}. Arm RC: as packaged ({setting} on top of v11\'s settings). Arm V11: the same package with '
                         + ', '.join(f'{a}={b}' for a, b in back.items()) + ', which is submitted v11\'s behaviour on the same worker.',
            arms={'RC': {'env': {}}, 'V11': {'env': dict(back)}}, opponent=label, opponentPackage=f'{HOST}/{package}',
            pairsPerArm=100, firstSeed=first + 2_000_000 * k, stoppingRule='Play all 400 games; arms interleaved by pair.',
            reading='Per arm: points with a paired bootstrap interval, W-D-L, failures, clocks; RC minus V11 on shared seeds.' + more_reading,
            selection='The goal\'s bar: RC not below V11. Read as: the paired difference RC minus V11 is zero or above, or negative by less than its own '
                      'resolution with an interval that includes zero and a point estimate no worse than -3 points; a difference below -3 points fails the check.',
            limits='200 games an arm resolve about seven points either way; a small loss against one old version cannot be told from none.' + more_limits)
        (here / f'plan_{rc.replace("-", "")}_check_{name}.json').write_text(json.dumps(check, indent=1))
    print('written for', rc, 'with', setting)


if __name__ == '__main__':
    main()
