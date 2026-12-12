"""Deterministic per-root role balance; no change to native leaf selection."""


def choose_root_role(roots, iteration, enabled=False):
    if not roots or iteration < 0:
        raise ValueError('Nonempty roots and nonnegative iteration required')
    index = iteration % len(roots)
    # Alternate the starting roles across roots, then swap them on every full
    # sweep. Prefix service differs by at most one for each individual root.
    role = bool((index + iteration // len(roots)) % 2) if enabled else bool(iteration % 2)
    return roots[index], role
