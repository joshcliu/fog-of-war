"""The single candidate/opponent command definition for repaired live matches."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FLAGS = ('--bounded', '--king-guard', '--deadline-contract', '--coalesced-kluss',
         '--resolve-throughout', '--royal-priority')


def candidate_command(manifest, seed, metrics):
    return [manifest['python'], str(ROOT / 'benchmarks/misty_royal_priority/adapter.py'),
            *FLAGS, '--seed', str(seed), '--stockfish', manifest['stockfish'],
            '--metrics', str(metrics)]


def incumbent_command(seed, metrics):
    return [str(ROOT / 'results/sketch5-2026-10-25/incumbent/reference/assets/obscuro'),
            '--mode', 'research', '--seconds', '1', '--worlds', '256', '--capacity', '1000000',
            '--retained-worlds', '4096', '--recovery-checkpoints', '0', '--seed', str(seed),
            '--metrics', str(metrics)]


def match_commands(manifest, seed, color, candidate_metrics, opponent_metrics):
    if color not in ('white', 'black'):
        raise ValueError('Invalid candidate color')
    candidate = candidate_command(manifest, seed, candidate_metrics)
    opponent = incumbent_command(seed + 1000000, opponent_metrics)
    return [candidate, opponent] if color == 'white' else [opponent, candidate]
