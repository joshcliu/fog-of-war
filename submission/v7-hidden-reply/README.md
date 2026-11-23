# Fogitos v7 hidden reply research players

This directory holds the exact Linux binary, source, source digests, protocol and tactical contract tested on Sketch5. The standalone and combined players share the binary. The combined player also enables Targeted Hidden Mobility. Both use the submitted v7 supervisor, sampler and Stockfish.

To reproduce the archives, run the following commands from the repository root with the submitted parent ZIP available at the first path.

```sh
python3 -m benchmarks.v7_hidden_reply.package dist/fogitos-v7-tactical32.zip submission/v7-hidden-reply /tmp/v7-hidden-reply.zip threat
python3 -m benchmarks.v7_hidden_reply.package dist/fogitos-v7-tactical32.zip submission/v7-hidden-reply /tmp/v7-hidden-reply-combined.zip combined
```

The expected SHA-256 values are `0c298adfa58951376403563fe3bca2c6125ab11ee97090da98f97f07fc6707e2` and `827c4c8cc24eade5d92edf9ce1010faca480f9ff7df2bd2076d42412e9d80390`, respectively.
