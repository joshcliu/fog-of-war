"""Do not publish a forecast if final mass aggregation crosses its deadline."""
import time

from .forecast import forecast as _forecast, unavailable


def forecast(query, providers, deadline, clock=time.monotonic):
    result = _forecast(query, providers, deadline, clock=clock)
    if result['supported'] and clock() >= deadline:
        return unavailable(query, 'deadline during final aggregation')
    return result
