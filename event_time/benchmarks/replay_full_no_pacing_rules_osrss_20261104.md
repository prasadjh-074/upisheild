# OS memory measurement follow-up — 2026-11-04

## Managed-shell attempt

The initial full replay completed in the managed shell, but macOS process
inspection was denied: `ps` failed with `operation not permitted`, and
`/usr/bin/time -l` ended with `sysctl kern.clockrate: Operation not permitted`
without emitting a maximum-resident-set value. That attempt is preserved in
`replay_full_no_pacing_rules_osrss_20261104.json`; Go heap and runtime `Sys`
are runtime measurements, not OS RSS.

## User-run native Terminal measurement

The user then ran the full command in regular macOS Terminal and supplied the
complete output. The replayer's machine-readable metrics are preserved in
`replay_full_no_pacing_rules_osrss_native_20261104.json` (SHA-256
`783b2c75edda1e375a890874802d5303cae0f2de8fdbb0b318bf8f14fb0d5a82`). The
external `/usr/bin/time -l` output from that same run reported:

| Measurement | Result |
|---|---:|
| Replay rows / timestamp groups | 5,078,345 / 15,018 |
| Replayer runtime / throughput | 76.104 s / 66,728.82 rows/s |
| `/usr/bin/time -l` wall time | 80.14 s |
| Maximum resident set size | 975,699,968 bytes (about 930 MiB) |
| Peak memory footprint | 947,422,504 bytes (about 904 MiB) |
| Peak Go heap / Go runtime `Sys` | 735,166,648 / 966,610,408 bytes |
| Late or rejected rows / work-budget exhaustion | 0 / 0 |

The maximum resident set size is below 2,000,000,000 bytes, so the synopsis's
2 GB memory target was met for this full replay on the user's darwin/arm64
machine. This is one observed run; it does not promise the same peak on other
machines or workloads. The Go runtime figures and macOS maximum RSS/footprint
are different measurements and are reported separately.

The native-terminal metrics file does not itself contain the `/usr/bin/time`
fields; those values come from the terminal output supplied by the user. The
managed-shell failure above remains useful context but no longer means the
memory target is unverified.
