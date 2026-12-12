# Fogitos game corpus, November 23

The strict dataset contains **23,613 distinct games and 2,226,369 plies**. It combines the first two files in the table. A ply is one move by one side. Across those games there are 5,960 distinct sequences of the first eight plies (or the entire game when shorter). The strict public file covers 25 of the 30 eligible teams.

| File | Games | Plies | Eligibility and content |
| --- | ---: | ---: | --- |
| [Local matches](https://github.com/joshcliu/fog-of-war/releases/download/course-archive-2026-12/local-v4plus.jsonl.gz) | 14,965 | 1,386,084 | Both seats have evidence of descent from submitted Fogitos v4 or later. Includes frozen releases and experimental descendants. Complete referee frames. |
| [Arena matches](https://github.com/joshcliu/fog-of-war/releases/download/course-archive-2026-12/arena-top30-v4plus.jsonl.gz) | 8,648 | 840,285 | Both teams rank in the top 30 of the November 22 snapshot and both played submission v4 or later. Complete referee frames. |
| [Earlier arena submissions](https://github.com/joshcliu/fog-of-war/releases/download/course-archive-2026-12/arena-top30-earlier.jsonl.gz) | 1,745 | 170,361 | Same top-30 rule with at least one earlier submission. Combine both arena files for a rank-only public sample. |
| [Other RL histories](https://github.com/joshcliu/fog-of-war/releases/download/course-archive-2026-12/other-rl.jsonl.gz) | 142,363 | 6,531,693 | Complete moves and outcomes from RL training and evaluation, with batch and game locators. These lack verified v4-or-later lineage on both sides. |

Rank is by team ID on a single date. The version is the one that played the particular game. Arena version numbers refer to each team's own sequence of submissions. The public sample covers collected replays. The November 23 internal census predates the new exact-engine 200-game head-to-head. [Frozen rankings and file checksums](manifest.json) · [Historical census](../../docs/sketch5-game-data-inventory.md)

Download the desired gzip files to this directory before running the example. The manifest contains file sizes and SHA-256 hashes.

## Read one game

From the repository root, stream either strict file one game at a time.

```python
import gzip
import json
from pathlib import Path

corpus = Path("data/quality-games-2026-11-23")
with gzip.open(corpus / "local-v4plus.jsonl.gz", "rt") as games:
    game = json.loads(next(games))

print(game["players"], game["result"], game["reason"])
for i, move in enumerate(game["moves"]):
    actor = "white" if i % 2 == 0 else "black"
    view_before_move = game["frames"][i][actor]
    print(actor, view_before_move, move)
```

Frame 0 is the initial position. Frame i+1 contains the position *after* move i in the zero-based moves list. Each frame in the strict files has both players' private views, the referee board or FEN, and both clocks. For a private-history model, use the acting player's observations and previously played own moves as inputs. The opponent's hidden move and referee board are available as training targets or for retrospective evaluation. RL rows instead link to the original batch via the repository-relative source path and zero-based gameIndex. Those batches may have learner features and targets. [Record builder](../../scripts/build_quality_game_corpus.py)

## Provenance and evaluation

The SHA-256 key identifies the complete sequence of moves. A trajectory occurs at most once across all four files. Each local seat links its evidenceId to the release or engine evidence in the lineage index. Of 23,287 inventoried internal referee histories, 8,223 lacked sufficient lineage evidence, 96 had a historical arena opponent play the prefix before two v7 bots took over, and three eligible histories repeated a trajectory already included. Keep these exclusions when replicating the count. [Seat lineage](lineage.json) · [Excluded local records](https://github.com/joshcliu/fog-of-war/releases/download/course-archive-2026-12/excluded-local.jsonl.gz)

There are 2,735 marked fork continuations in the strict local file. These include their shared prefixes. Group sibling forks, repeated openings and related opponent versions when making train/test splits. Study and forkOrigin locate the original records. A held-out game sharing a long prefix with a training game can inflate prediction accuracy. Keep terminal reasons when analyzing failures.

The audit checked every published game's identity, outcome encoding, duplicate status and cohort counts, plus frame counts and seat eligibility for the full replays. It replayed 32 games per file through the course referee, checking move legality and comparing both private views and board placement wherever frames exist. All file digests matched. [Audit results](audit.json) · [Audit script](../../scripts/audit_quality_game_corpus.py)
