# Rejected experimental sampler

This directory preserves the V1/V2 implementation as a negative control. Its
source-selection loop omits a zero-weight trial when it encounters an already
certified impossible source, which biases the returned importance weights.

Do not integrate it into a bot or treat its original passing qualification as
evidence of correct sampling. See
`docs/proof-sampler-source-accounting-2026-11-18.md` and the isolated repair in
`benchmarks/proof_sampler_repair`. Frozen playing bots do not import either.
