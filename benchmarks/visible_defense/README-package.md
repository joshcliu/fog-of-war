# Fogitos Visible Defense RC1

This experimental Fog of War chess player runs the deployed Fogitos v5 search and evaluation with the Opponent Slip reply model. At an opponent decision the solver assigns one eighth of the probability to a modeled mistake. The new model spreads that mass across represented moves that survive an immediate threat the simulated opponent could see. The other seven eighths follow that player's strategic response. The search keeps every legal action available. An immediate king capture remains eligible. If every represented move exposes the king, the error distribution is uniform over the whole menu.

Run `python3 -I -S -B launch.py` on compatible x86-64 Linux using the arena protocol. For a local match, add `--seed N --metrics /path/to/game.jsonl`. The private metrics include searched opponent menus, menus where the distribution changed, and missing observations. See the accompanying study records for qualification and match results.
