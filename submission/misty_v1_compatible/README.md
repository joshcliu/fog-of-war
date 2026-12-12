# Deployment bootstrap draft

This is an untested template without a bot payload. Do not submit this directory.
It preserves the selected bot's five fixed policy flags but uses a separately
recorded operating-system compatibility policy. The strict research launcher and
all current benchmark artifacts remain unchanged.

When THP controls work, this bootstrap disables THP for its own process and
verifies the result before importing the bot. Owned Stockfish children inherit
the process setting. If the initial query returns `EINVAL`, this explicit
deployment profile continues and records an unsupported, unverified state in
both stderr and launch telemetry. It does not claim THP is disabled or infer that
the host is gVisor. Other query errors, setter failures, or verification failures
are fatal.

The source review found this unsupported-query behavior in upstream gVisor.
The course's exact runtime has not been tested. Stubbed branch tests, a native
inheritance probe, isolated import/startup tests and full deployment smoke games
must precede any upload. Accepting an unsupported operation does not establish
equivalent timing, memory use or playing strength in a different sandbox.

The strict export protocol still produces the original Linux draft. This new
bootstrap is not yet included by any export or dispatch protocol.
