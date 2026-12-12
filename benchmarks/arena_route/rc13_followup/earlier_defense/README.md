# Can we prevent an ambiguous defense one move earlier?

The earlier king-loss study found positions where an informed player could escape but private sightings left the replies indistinguishable. We went back one more own move. For each legal choice we checked how often a player who saw only the next two private observations could defend its king, and how often the same player could defend it if told exactly which reply the opponent played. An alternative had to reduce both the overall risk and the risk specifically attributable to the missing information by five percentage points. Immediate safety could only improve or stay equal. [Registered design](protocol.json)

| Opponent and original outcome | Selected | Shadow belief survived | True placement in sampled roots | Opportunities |
| --- | ---: | ---: | ---: | ---: |
| v10 ambiguous king loss | 25 | 3 | 1 | 0 |
| v10 matched win or draw | 25 | 7 | 2 | 0 |
| v9 ambiguous king loss | 17 | 4 | 2 | 1 |
| v9 matched win or draw | 16 | 7 | 2 | 0 |

The fast reconstruction used a much smaller, uniform belief from move one. It could reach only seven of the 42 selected losses. Live RC13 uses a larger, weighted belief with repair. The study cannot estimate how many of these games the live bot could have saved. It failed its coverage gate, and no matches were entered for this rule. The preserved rows include every abstention. [Grader and private wire](grade.py) · [Native calculation](probe.cpp) · [Counts and independent checks](../../../../results/arena-route/rc13-earlier-defense-20261130-v1/decision.json)

There was one verifiable example. Against v9, as White on move 68 of pair 034, the reconstruction retained six boards including the true placement. After the played h5–h6, hiding the opponent reply cost 5.61 percentage points of next-turn king safety under a uniform legal opponent. Both g4–g5 and h5–h4 gave the same immediate safety and reduced that information cost to zero. The course referee independently reproduced all three action scores. Terminal points for the two alternatives are unknown. [Independent example](../../../../results/arena-route/rc13-earlier-defense-20261130-v1/witness.json)
