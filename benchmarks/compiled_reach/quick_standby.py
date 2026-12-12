"""Save a king-checked policy before optional expensive material refinement.

Apply to the qualified publication-repair source, never a frozen archive.
The early policy uses the same extraction, royal capture, legal mask and king
sample as final publication. Optional SEE/catastrophe stages still run at the
end; cancellation retains the earlier policy with its actual evidence.
"""
from pathlib import Path
from benchmarks.opponent_slip.native import replace


def patch(source: Path):
    runtime = source / 'src/fow_bounded.py'
    code = runtime.read_text()
    code = replace(code,
        "    phase = turn.phase\n    try:\n        turn.phase = 'commit'\n        callback(solution)\n    finally:\n        turn.phase = phase",
        """    phase = turn.phase
    previous = getattr(turn, 'priming_decision', False)
    try:
        turn.phase = 'commit'
        turn.priming_decision = ENABLE_QUICK_STANDBY
        callback(solution)
    finally:
        turn.priming_decision = previous
        turn.phase = phase""")
    code = replace(code,
        "turn.fully_checked_decision = dict(move=move, iterations=solution.iterations,",
        "turn.fully_checked_decision = dict(move=move, iterations=solution.iterations,\n"
        "            kind=('king_checked_policy' if getattr(turn, 'priming_decision', False) else 'full_commit'),")
    code += '\n\nENABLE_QUICK_STANDBY = False\n'
    compile(code, str(runtime), 'exec')
    runtime.write_text(code)
    engine = source / 'src/fow_chess/engine_v2.py'
    code = engine.read_text()
    anchor = '            _bounded.prepare_king_guard(self, solution.action_values_at_root)\n'
    code = replace(code, anchor, anchor + '''
            if (_bounded.deadline_refinement_active()
                    and getattr(_bounded.CURRENT, 'priming_decision', False)):
                # This policy is checked before optional expensive refinements.
                # It is not described as a completed material/catastrophe scan.
                if self.win_fast:
                    move = self._prefer_immediate_royal_capture(
                        move, roots, solution.action_values_at_root)
                if self.queen_promo_tiebreak:
                    move = self.rules.normalize_committed_move(move)
                move = _apply_legal_move_mask(self.rules, move, legal_moves,
                    solution.action_values_at_root, purified.strategy)
                move = _bounded.complete_decision(solution, move, guard_start)
                _bounded.commit_stage('king_checked_policy', move)
                return move
''')
    compile(code, str(engine), 'exec')
    engine.write_text(code)
