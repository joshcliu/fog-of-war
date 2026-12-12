"""Audit the frozen controller's atomic optional-guard cancellation contract."""
OPTIONAL_GUARDS = {'_commit_material_check', '_catastrophe_prune'}


def audit_row(row):
    guards = row.get('guards', [])
    assert row['guardIncomplete'] == any(not g['completed'] for g in guards)
    for guard in guards:
        assert guard['name'] in OPTIONAL_GUARDS
        if not guard['completed']:
            assert guard['input'] == guard['output'], 'Interrupted guard changed its input move'
    if row['source'] != 'emergency':
        king = row.get('kingGuard') or {}
        assert king.get('completed'), 'Required independent king-risk scan incomplete'
        assert king['endpoint'] == row['endpoint'] and king['digest'] == row['digest']
        assert king['output'] == row['move'], 'Published move differs from final king guard'
        assert row['iterations'] > 0 and row['currentWorlds'] > 0
    return sum(not g['completed'] for g in guards)
