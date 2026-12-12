"""Change the odds only when the release publishes competing moves."""
import math


def probabilities(p, direction):
    if direction not in ('modal','other'):
        raise ValueError('unknown preference')
    if len(p)<2 or max(p.values())>.90:
        return None
    top=max(p.values())
    leaders={m for m,v in p.items() if abs(v-top)<=1e-12}
    if len(leaders)==len(p):
        return None
    weights={m:v*(2 if (m in leaders)==(direction=='modal') else 1) for m,v in p.items()}
    total=math.fsum(weights.values())
    return {m:v/total for m,v in weights.items()}


def coupled_choice(p,q,native,rng):
    """Preserve the native draw whenever the two distributions overlap."""
    if q[native]>=p[native] or rng.random()<q[native]/p[native]:
        return native
    excess=[(m,q[m]-p[m]) for m in sorted(p) if q[m]>p[m]]
    return rng.choices([m for m,_ in excess],weights=[v for _,v in excess],k=1)[0]
