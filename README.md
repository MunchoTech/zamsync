# ZamSync

A test bench for one question: **which way of syncing an offline data-collection app loses the fewest records for the least money on Zambian mobile networks?**

It records real network conditions, replays them in a simulator, runs four sync designs and three sync schedules through them, and scores each on data cost, data at risk, delay, failures and correctness.

> **Status: prototype.** Everything runs and is tested, but the network traces it ships with are *synthetic*. Numbers marked `ASSUMPTION` in the code are placeholders. The results only become findings once you replace them with your own measurements (see `RESEARCH.md`).

## Quick start (Arch Linux)

```bash
cd zamsync
python -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'

pytest                                              # 30 tests, about 2 seconds
python -m zamsync.experiment --days 14 --seeds 5    # 180 simulations, under a minute
```

Results land in `results/`:

- `summary.md`: a table per network type, sorted from safest to riskiest
- `runs.csv`: one row per simulation, for your own analysis
- `tradeoff.png`: cost against data at risk (lower left is better)

## What is inside

```text
zamsync/
  crdt.py          The shared data model: every form field is a last-writer-wins register.
                   Also keeps a Merkle tree so replicas can be compared cheaply.
  traces.py        Network traces: synthetic generator, CSV format, converter for real logs.
  network.py       How long a request takes on a trace, whether it survives, what it costs.
  workload.py      Two health workers editing a shared household register.
  sync/            The four sync designs (one file each).
  schedulers.py    When to sync: every 30 min, on connect, or forecast.
  sim.py           The simulation loop and all metrics.
  experiment.py    Runs the full grid in parallel.
  report.py        Summary tables and the chart.
logger/probe.py    Real network logger for a laptop or an Android phone (Termux).
server/probe_server.py   The tiny server the logger talks to.
emulation/replay_netem.py   Replays a trace on a real interface with Linux tc/netem.
tests/             CRDT laws, network model, trace handling, end-to-end convergence.
RESEARCH.md        What to read, what to find out, and what to replace.
```

## The designs being compared

| Sync method | How it works | Round trips | Remembers state? |
|---|---|---|---|
| Batch upload | Send whole changed records; newest record wins | 1 | Yes (log position) |
| Full-state | Send the entire database both ways; merge field by field | 1 | No |
| Delta | Send only unacknowledged field changes; merge field by field | 1 | Yes (buffer + log position) |
| Digest | Compare Merkle trees level by level, then swap the differing entries | depth + 1 (4 by default) | No |

| Schedule | Rule |
|---|---|
| Every 30 min | Like an Android background job with a network requirement |
| On connect | Sync as soon as there is something to send, with back-off on failure |
| Forecast | Batch changes, but sync early when the next hour usually has poor connectivity or the published load-shedding schedule says towers are about to lose backup power |

## The metrics

- **Cost per 1,000 writes**: billed bytes (including handshakes, headers, retransmissions and transfers that failed half-way) times the data price.
- **Data at risk**: for each phone and field, the hours its latest change existed only on that phone. This is the project's own metric; reported in field-hours per 1,000 writes.
- **Wait**: minutes until the server holds a change (median and 95th percentile).
- **Failed %**: sessions cut off by an outage, a stall or a timeout.
- **Lost updates**: fields where the server ends up with a different value than field-level last-writer-wins would give. Batch upload loses edits when two phones change different fields of the same record offline.
- **Converged**: after a final sync on a perfect network, every replica is identical.

## Collecting real traces

1. Run the server somewhere reachable from the internet (a small cloud VM, or a university server):
   `python server/probe_server.py --port 8080`, ideally behind HTTPS.
2. On each phone (one per operator), install Termux and Termux:API from F-Droid, then:
   ```bash
   pkg install python termux-api
   termux-wake-lock
   python logger/probe.py --server https://YOUR_SERVER --operator mtn --out mtn.jsonl
   ```
3. Convert and run:
   ```bash
   python -m zamsync.traces convert --probes mtn.jsonl --out data/real/mtn.csv
   python -m zamsync.experiment --trace data/real/mtn.csv --schedule data/real/zesco.json --out results_real
   ```
   `zesco.json` is the published load-shedding schedule for the area, in the same format as `data/synthetic/*.schedule.json`.

## Working on it with Claude Code

```bash
cd zamsync && claude
```

Good first requests: "explain how sim.py computes data at risk", "add an operation-log sync method using Automerge-style ops", "add a test that digest sync converges after a phone is reinstalled". Read and understand every change before you keep it. You will have to defend it in your viva.
