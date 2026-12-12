"""One command definition for soft-selection validation and scored matches."""
from pathlib import Path
from benchmarks.misty_royal_priority.commands import incumbent_command

ROOT = Path(__file__).resolve().parents[2]
FLAGS = ('--bounded', '--king-guard', '--deadline-contract', '--coalesced-kluss',
         '--resolve-throughout', '--tree-refinement', '--soft-neighborhood')


def candidate_command(manifest, seed, metrics):
    return [manifest['python'], str(ROOT / 'benchmarks/misty_soft_selection/adapter.py'),
            *FLAGS, '--source', manifest['source'], '--seed', str(seed),
            '--stockfish', manifest['stockfish'], '--metrics', str(metrics)]


def match_commands(manifest, seed, color, candidate_metrics, opponent_metrics):
    if color not in ('white', 'black'):
        raise ValueError('Invalid candidate color')
    candidate = candidate_command(manifest, seed, candidate_metrics)
    opponent = incumbent_command(seed + 1000000, opponent_metrics)
    return [candidate, opponent] if color == 'white' else [opponent, candidate]
