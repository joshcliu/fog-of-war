"""Combine frozen sampled worlds with a private-history estimate of opened lines."""


def posterior_risk(hits, worlds, private_probability, complete_support=False):
    """Add four private-history pseudo-observations to sampled line exposure."""
    if not 0 <= hits <= worlds or not 0 <= private_probability <= 1:
        raise ValueError("Invalid ray counts or probability")
    if worlds and complete_support:
        return hits / worlds
    return (hits + 4 * private_probability)/(worlds + 4)
