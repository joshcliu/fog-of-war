# RC13 solver time versus tree growth

Joshua deferred this study on November 30 before any safety or strength games started. Its controller exited and held zero lanes. The next scheduled work supplies the ordinary-clock controls for the T2 comparison. [Deferral receipt](../../../../../results/arena-route/rc13-clock-solver-share-20261130-v1/deferred.json) · [Replacement study](../matched_controls/README.md)

Sketch5 queued this study on November 30 after the 2,000-game clock validation. It waits for the complete validated ledger and a verdict from that run. Either strength verdict allows the follow-up. Any infrastructure or provenance error stops the queue for review.

The four arms cross stock and half-second clocks with two settings for the solver’s wait after each strategy update. A multiplier of 1 gives the expansion threads about the duration of the last pass to work on the tree. A multiplier of 0.5 halves that target. The 250 ms cap and wait for queued workers still apply. Search deadlines, release binaries, policies and root settings are held fixed within each clock. Shorter waits might buy more strategy updates while sacrificing useful continuations.

After 16 safety games, each arm plays 200 full games against submitted v10 and 100 against submitted v9. Both seats and all four arms share a seed block. The primary comparison is the change in v10 points when the wait is halved, averaged over the two clocks. The final report also shows the effect for each clock, v9 transfer, update and expansion rates, clock safety and paired intervals.

[Protocol](protocol.json) · [Queue receipt](../../../../../results/arena-route/rc13-clock-solver-share-20261130-v1/queue-receipt.json) · [Standings when queued](../../../../../results/arena-route/rc13-clock-solver-share-20261130-v1/at-queue.json)
