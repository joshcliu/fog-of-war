#!/usr/bin/env python3
"""Write the settings of up to three candidates on rc10's base (worker fast91) and the plans that confirm them.

  python make_rc_confirm.py NOW "WHY" NAME "KEY=VALUE KEY=VALUE" "what it is" [NAME "..." "..."] ...

NOW: UTC time of registration (HH:MM). WHY: how the candidates were chosen (goes into every plan's rationale).
NAME: rc15, rc16, ... Writes release/settings_v12_NAME.json, release/plan_v12fog_confirm_{v9,def,spar}.json,
release/plan_v12fog_confirm_smoke.json and release/queue-confirm.sh. Small text work only; nothing is run.
"""
import hashlib
import json
import sys

now, why = sys.argv[1], sys.argv[2]
cands = [(sys.argv[i], dict(a.split('=', 1) for a in sys.argv[i + 1].split()), sys.argv[i + 2]) for i in range(3, len(sys.argv), 3)]
R = '/mnt/md0/jcliu/fow-arena-route'
written = []

for name, switches, what in cands:
    s = json.load(open('release/settings_v12_rc10.json'))
    s['defaults'].update(switches)
    s['notes'] += (f"\n\n**Fog terms (v12-{name}, worker fast91).** The search values every leaf with the whole board in sight and its "
                   "opponent replies knowing where our men are, so what lives on not being seen is worth nothing to it. Three terms "
                   "put that back, each off unless set: the fog shelter (`FOW_LEAF_SHELTER`: a price per line to our king along "
                   "which we cannot see), runners (`FOW_LEAF_RUN`, `FOW_LEAF_RUN_THEIRS`: our advanced pawns the opponent does not "
                   "see, and theirs that we do not, once the heavy pieces thin out), and the unanswered check (`FOW_SLIP` with "
                   "`FOW_LEAF_SILENT`: an attack on the king from the fog keeps its chance of winning at once when the search looks "
                   f"past it, rising from our move 8 to 24). {what} Set here: {json.dumps(switches)}. Everything else is v12-rc10's: "
                   "Black's opening line, the opening defence, the line veto and the no-repeat rule.")
    f = f'release/settings_v12_{name}.json'
    open(f, 'w').write(json.dumps(s, indent=1) + '\n')
    written.append(f)

base = json.load(open('release/plan_v12rc14_def.json'))
spar = json.load(open('release/plan_v12rc14_spar.json'))
common = {k: base[k] for k in ('clock', 'python', 'scoring', 'seeds')}
arms = {'R10': {'env': {}, 'package': f'{R}/release/v12-rc10'}}
for name, _, _ in cands:
    arms[name.upper()] = {'env': {}, 'package': f'{R}/release/v12-{name}'}
listing = '; '.join(f"{name.upper()} = v12-rc10's settings plus {json.dumps(sw)} ({what})" for name, sw, what in cands)
games = 100 * len(arms)
legs = [
    ('v9', f'{R}/release/v9-rc3', None, 2994000001, 'runner.py',
     'release/v9-rc3 (submitted v9: even-draw belief; in a saved 400-game run it left 30% of the attacks on its king from the fog unanswered, as arena teams below the top ten do, and scores 33 to 37% against our build, so it stands for the mid-table where three quarters of our dropped points are)'),
    ('def', f'{R}/release/v12-def', None, 2996000001, 'runner.py', 'release/v12-def (rc9 with the lines off, the fog-bound twin)'),
    ('spar', f'{R}/release/v12-def', spar['opponentEnv'], 2998000001, 'runner_spar.py',
     'release/v12-def told the true board at every root draw (the stand-in for the top seven)'),
]
for tag, opp, env, seed, runner, text in legs:
    p = dict(common)
    p.update({
        'registeredAt': '2026-12-10',
        'id': f'arena-route-v12fog-confirm-{tag}-2026-12-10-v1',
        'candidatePackage': f'{R}/release/v12-{cands[0][0]}',
        'opponentPackage': opp,
        'opponent': text,
        'arms': arms,
        'pairsPerArm': 50,
        'firstSeed': seed,
        'question': 'Are the candidates as packaged at least as good as v12-rc10 as packaged, on fresh seeds, against this opponent, and which of them is better?',
        'rationale': f"Written at {now} UTC on 2026-12-10 before any game. One of three legs (submitted v9, fog-bound twin, board-told opponent), played in that order by src/queue-confirm.sh. {why} Candidates: {listing}. Every arm is a package as it would be uploaded; rc10 is the paired reference because it is the build already offered to the owner.",
        'resources': f'Lanes of two physical cores (four threads) shared by both bots on Sketch5. Runner: src/{runner}, 62 lanes; the speed rule applies.',
        'stopping': f"All pairs are played ({games} games a leg). The host script stops the runner if the opponent's speed over games started in the last ten minutes (at least 20) is under 1,100 expansions per search second twice in a row; that is recorded as an early stop. A leg that ends incomplete or with a failure stops the queue.",
        'reading': 'First moves and scripted-move share by arm; the terms at work (open lines, blind king losses, first promotions, attacks from the fog given and unanswered); then each candidate minus R10 as a paired difference with its interval, failures, lowest clocks, by colour. The three legs are also pooled per candidate.',
        'decision': "A candidate is copied to dist/ and offered to the owner if: no failure and no final clock under 10 s in any leg; no leg's interval lies wholly below zero; its pool over the three legs (150 pairs) is zero or above. If more than one qualifies, the one with the higher pool is offered and the other named. A candidate is called stronger than rc10 only if its pooled interval is clear of zero, or its interval against submitted v9 is clear of zero while neither other leg is below -5; otherwise it is offered as level here with the arena evidence for each term stated, and the owner chooses. A candidate with a leg wholly below zero is withdrawn. Nothing is uploaded by me.",
        'limits': '50 pairs a leg resolve about twelve points, a pool about seven. The candidates were chosen as the best-looking of a seven-arm screen, so their screen scores flatter them; these legs are the unbiased reading. Our own family answers attacks from the fog about twice as often as arena teams do, submitted v9 about as often as the arena mid-table. Three stand-ins are not the arena.',
    })
    if env:
        p['opponentEnv'] = env
    f = f'release/plan_v12fog_confirm_{tag}.json'
    open(f, 'w').write(json.dumps(p, indent=1) + '\n')
    written.append(f)

smoke = dict(common)
smoke.update({'registeredAt': '2026-12-10', 'id': 'arena-route-v12fog-confirm-smoke-2026-12-10-v1',
              'candidatePackage': f'{R}/release/v12-{cands[0][0]}', 'opponentPackage': f'{R}/release/v9-rc3',
              'opponent': 'release/v9-rc3', 'arms': arms, 'pairsPerArm': 2, 'firstSeed': 2991999001,
              'question': 'Do the candidate packages play complete games with their settings in force?',
              'rationale': f'Written at {now} UTC on 2026-12-10. Smoke before the confirmation legs; not scored.',
              'resources': 'One lane a game.', 'stopping': 'All games.', 'reading': 'Failures, clocks, the terms\' metrics by arm.',
              'decision': 'The legs start only if every row is in with no failure.', 'limits': 'A smoke.'})
f = 'release/plan_v12fog_confirm_smoke.json'
open(f, 'w').write(json.dumps(smoke, indent=1) + '\n')
written.append(f)

names = ' '.join(name for name, _, _ in cands)
q = f'''#!/bin/bash
# Sketch5: package the candidates ({names}) on worker fast91, check each zip, play a smoke, then the three
# confirmation legs (submitted v9, the twin, the board-told opponent), one after another on 62 lanes with the
# day's speed rule. Each step runs only if the one before was clean. Started by hand when no scored game plays.
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
CPUS=0-79,84-127,128-207,212-255
for N in {names}; do
  if [ ! -e release/v12-$N.zip ]; then
    $P -B src/release/package.py /mnt/md0/jcliu/fow-arena-route v12-$N v7-fast91 sf-fast-sse2 3 src/release/settings_v12_$N.json 2>&1 | tail -n 3
  fi
  [ -e release/v12-$N.zip ] || {{ echo "v12-$N not packaged: stopping"; exit 1; }}
  ZIPCHECK_CPUS=124,252,125,253 $P -B src/zip_check_cpus.py release/v12-$N.zip > runs/zipcheck-v12-$N.log 2>&1
  echo "$(date -u +%H:%M:%S) v12-$N zip check exit $? : $(tail -n 1 runs/zipcheck-v12-$N.log | cut -c1-200)"
  sha256sum release/v12-$N.zip
done
SMOKE=runs/v12fog-confirm-smoke
if [ -e $SMOKE ]; then echo "not started: $SMOKE exists"; exit 1; fi
$P -B src/runner.py run --plan src/release/plan_v12fog_confirm_smoke.json --out $SMOKE --lanes {4 * len(arms)} --min-lanes 4 --busy-limit 1.01 --allowed-cpus $CPUS > $SMOKE.log 2>&1
LINE=$(python3 src/undo_watch.py $SMOKE 2>/dev/null | grep "rows ")
echo "$(date -u +%H:%M:%S) smoke: $LINE"
python3 -B src/fog_metric.py $SMOKE 2>&1 | cut -c1-330
ROWS=$(wc -l < $SMOKE/rows.jsonl 2>/dev/null || echo 0)
if [ "$ROWS" -ne {4 * len(arms)} ] || ! echo "$LINE" | grep -q "failures {{}}"; then echo "smoke not clean (rows $ROWS): stopping for review"; exit 1; fi
leg() {{   # leg RUNNER PLAN RUN GAMES
  RUNNER=$1; PLAN=$2; RUN=$3; GAMES=$4
  if [ -e $RUN ]; then echo "not started: $RUN exists"; return 1; fi
  $P -B src/$RUNNER run --plan src/release/$PLAN --out $RUN \\
     --lanes 62 --min-lanes 31 --busy-limit 1.01 --allowed-cpus $CPUS > $RUN.log 2>&1 &
  PID=$!
  echo "$RUN: runner $PID started $(date -u +%H:%M:%S)"
  LOW=0
  while kill -0 $PID 2>/dev/null; do
    sleep 300
    kill -0 $PID 2>/dev/null || break
    LINE=$(nice -n 19 python3 src/undo_watch.py $RUN 2>/dev/null | tail -n 1)
    N=$(echo "$LINE" | sed -n 's/.*last 10 min: \\([0-9]*\\) speed.*/\\1/p'); V=$(echo "$LINE" | sed -n 's/.*speed \\([0-9]*\\) expansions.*/\\1/p')
    if [ -n "$N" ] && [ -n "$V" ] && [ "$N" -ge 20 ] && [ "$V" -lt 1100 ]; then LOW=$((LOW+1)); else LOW=0; fi
    echo "$(date -u +%H:%M:%S) $RUN rows $(wc -l < $RUN/rows.jsonl 2>/dev/null) started-in-10-min $N speed $V low-in-a-row $LOW"
    if [ "$LOW" -ge 2 ]; then echo "speed rule: stopping runner $PID"; kill -TERM $PID; break; fi
  done
  wait $PID 2>/dev/null
  ROWS=$(wc -l < $RUN/rows.jsonl 2>/dev/null); ROWS=${{ROWS:-0}}
  BAD=$(python3 -c "
import json,sys
print(sum(1 for l in open(sys.argv[1]) if (lambda r: r.get('failedSide') or r.get('infra'))(json.loads(l))))" $RUN/rows.jsonl 2>/dev/null); BAD=${{BAD:-1}}
  echo "$RUN: ended $(date -u +%H:%M:%S) rows $ROWS of $GAMES, rows with a failure $BAD"
  [ "$ROWS" -ge "$GAMES" ] && [ "$BAD" -eq 0 ]
}}
leg runner.py plan_v12fog_confirm_v9.json runs/v12fog-confirm-v9 {games} || {{ echo "queue stopped after the first leg"; exit 1; }}
leg runner.py plan_v12fog_confirm_def.json runs/v12fog-confirm-def {games} || {{ echo "queue stopped after the second leg"; exit 1; }}
leg runner_spar.py plan_v12fog_confirm_spar.json runs/v12fog-confirm-spar {games} || {{ echo "queue stopped after the third leg"; exit 1; }}
echo "queue complete $(date -u +%H:%M:%S)"
'''
open('release/queue-confirm.sh', 'w').write(q)
written.append('release/queue-confirm.sh')
for f in written:
    print(hashlib.sha256(open(f, 'rb').read()).hexdigest(), f)
