"""Read the prospective RC23 fork ledgers, optionally archive and independently regrade."""
from support import HERE, PLAN
from score23 import verify_origin
import fetch22

fetch22.HERE = HERE
fetch22.PLAN = PLAN
fetch22.OUT = HERE.parents[2] / "results/arena-route" / PLAN["id"]
fetch22.verify_origin = verify_origin

if __name__ == "__main__":
    fetch22.main()
