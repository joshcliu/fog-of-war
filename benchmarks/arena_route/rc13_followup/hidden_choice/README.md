# Can RC13 force the opponent to guess?

We checked all 44,257 candidate decisions in the A3 and RC12 replay archives. A certificate consists of two legal moves that give the opponent identical private sights and identical legal menus. Each move admits a saving reply. Their sets of saving replies are disjoint. Secretly mixing the two moves equally therefore gives at least a 50% chance of an immediate king win on that particular board. The course referee independently checked the two reply sets for a representative certificate at each of 383 qualifying decisions. It also verified every reported deterministic move that defeats every reply.

| Archive | Decisions with a certified pair | Games with a missed pair | Of those games, original draws or losses | Nonwins with a missed deterministic win |
|---|---:|---:|---:|---:|
| RC13 settings vs v10 | 77 | 24 | 1 | 1 |
| RC13 settings vs v9 | 42 | 15 | 1 | 1 |
| RC13 settings vs v8 | 74 | 19 | 5 | 0 |
| RC12 vs v10 | 61 | 26 | 2 | 2 |
| RC12 vs v9 | 42 | 13 | 0 | 0 |
| RC12 vs v8 | 87 | 23 | 0 | 0 |

A pair counts as missed only if the played move belonged to no certified pair and there was no superior deterministic forcing move. In RC13-settings pair 065, White played d2–f2 on move 47 and eventually lost. White could play d2–d7 or d2–d8 with precisely the same view for Black. After d2–d8, only g8–f7 and g8–g7 saved Black's king. Those two moves both lost it after d2–d7. Black had 22 legal replies. The identity of the true board was supplied for this diagnostic.

Both one-turn detectors missed their preregistered opportunity thresholds. An earlier Fogitos implementation played a similar attack policy and changed two decisions in 48 normal games. Here the exhaustive test localizes the limitation in RC13: the combinations exist, but most of the missed ones arose in games RC13 already won. A future experiment would have to test **creating the ambiguity earlier** or profiting from more gradual positional gains. It cannot claim credit by counting these certificates as saved games.

[Protocol](protocol.json) · [All verified pairs and deterministic moves](../../../../results/arena-route/rc13-hidden-choice-20261130-v1/decision.json.gz)
