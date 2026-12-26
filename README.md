# Superserve wake readiness receipt

Independent synthetic offline prototype inspired by Superserve's explicit pause/resume and command execution workflow. The real [resume endpoint documentation](https://docs.superserve.ai/api-reference/sandboxes/resume-a-paused-sandbox) describes a successful response as an active sandbox; [command documentation](https://docs.superserve.ai/sdk-reference/commands) reports command exit status. These are separate useful signals. Our fictional harness asks a narrower question: after requesting resume, does the specific application readiness probe actually complete successfully within its budget?

## Run

Requires Python 3.9+ standard library only.

```sh
python -m unittest -v
python main.py demo.json
```

Synthetic notebook VM fixture: wake A is active after 50 ms and passes its probe in 120 ms. Wake B is also active after 50 ms but its first probe fails, then succeeds only at 300 ms, over the 200 ms budget. Wake C has active evidence but only an old wake's successful probe, and wake D has probe evidence but no matching active observation. Outcome HOLD, 1/4 READY. No timing was measured against Superserve or any real service.

## Input/output

Each attempt defines opaque unique wake ID, expected VM and probe IDs, request time, end of observation window, and inclusive latency budget (nonnegative integer milliseconds). Explicit active observations carry wake/VM IDs and timestamp. Probe terminal observations additionally carry probe ID, unique invocation ID (one ID per launch), start timestamp, and integer exit status 0–255. All times use one synthetic monotonic clock. Evidence outside the window or for another wake, VM or probe ID is excluded, exact duplicates counted once. A qualifying probe must start on or after the matching observed active status and succeed. Conflicting matched terminal observations for the same invocation hold the result. Input order does not affect results.

Receipt states:
- READY: qualifying success within inclusive budget.
- OVER_BUDGET: qualifying first success beyond budget.
- NO_SUCCESSFUL_PROBE: active observed, no qualifying successful result.
- MISSING_ACTIVE: no matching active observation.
- CONFLICTING_PROBE: incompatible terminal evidence for one matched invocation.

Exit 0 when every attempt ready; 1 for valid HOLD; 2 for malformed/unreadable input. A missing signal is not proof of a failure.

## Limitations

This synthetic receipt is not a company integration, uptime benchmark, VM state verification, or gap claim. It trusts supplied observations and one common clock, does not authenticate records, and does not run any probe, start a VM, or connect to a network. It evaluates only explicitly observed active milestones, not automatic resume on commands or later loss of service. Use application-specific readiness probes in real deployment; a zero exit status here means only the supplied test reported success.

Primary evidence checked Dec 26, 2026: [YC F26 profile](https://www.ycombinator.com/companies/superserve), [Superserve introduction](https://docs.superserve.ai/introduction), [resume API documentation](https://docs.superserve.ai/api-reference/sandboxes/resume-a-paused-sandbox), [commands reference](https://docs.superserve.ai/sdk-reference/commands).
