# opencode-bench-plusplus

[Live community leaderboard](https://knopkem.github.io/opencode-bench-plusplus/) ·
[Submit a result](https://github.com/knopkem/opencode-bench-plusplus/issues/new?template=benchmark-result.yml)

**opencode-bench-plusplus** is a local-LLM benchmark for OpenCode models. One command gives a
model an isolated Go object store, lets it implement and verify the protocol,
then builds the result and runs a hidden black-box suite.

There is no model list in this repo. `bench.py` reads the local `opencode`
configuration, so local providers such as LM Studio, llama.cpp and MLX appear
automatically with your own hardware and variants.

## What the model does

Each run copies `tasks/locker/seed/` into a fresh workdir and adds
`tasks/locker/PROMPT.md` as `PROMPT.md`. The seed is a working but naive Go
HTTP object store: direct writes, in-place metadata, no locking, no
Range/conditional handling, no multipart support and read-all uploads.

The model must preserve the CLI/HTTP contract while implementing durability,
concurrency, multipart state transitions, listings, batching and streaming
within the frozen limits. The hidden suite is mounted only after the agent
exits.

## Quick start

```bash
./bench.py build                 # build the benchmark image once
./bench.py check                 # prompt, seed, manifest, limits and image
./bench.py models --provider NAME
./bench.py run --model provider/model
./bench.py run --model provider/model --variant all --keep-going
./bench.py status
./bench.py preview --run RUN_ID  # run the built bin/locker server
./bench.py leaderboard           # serve + open the local leaderboard
./bench.py leaderboard --write   # write the local page only
./bench.py rescore --run RUN_ID  # rebuild + rerun the hidden suite
./bench.py backfill --all        # recompute effort/token metrics
./bench.py report                # table plus failing subcases
./bench.py submit --run RUN_ID --print  # JSON block for the issue form
./bench.py submit --run RUN_ID --gh --repo knopkem/opencode-bench-plusplus
./bench.py moderate --issue N --hide    # hide a community result
python3 -m unittest discover -s tests
```

Docker/OrbStack must be running (`docker info`). `--engine podman` uses the
same CLI shape.

## Grading

opencode-bench-plusplus uses seed-normalised scoring:

- P0 is a regression gate and is not scored.
- Every subcase the untouched seed passes is also a regression gate.
- Quality is mean family credit over P1/P2 families that have seed-failing
  subcases. A completely saturated family is a gate, not a scored family.
- The unchanged seed therefore scores `0.0`; passing all challenge subcases
  scores `1.0`.
- Eligible means a valid suite result, successful build, all P0 subcases, no
  baseline regressions and quality at least `0.80`.

The frozen manifest is `tasks/locker/tests/manifest.json`: internal suite
version `locker-v5`, fixture seed `20261106`, 16 families and 73 subcases
(P0 8 / P1 42 / P2 23). Twelve P1/P2 families and 58 seed-failing subcases
have scoring headroom.

## Test families

| Family | Brief purpose |
|---|---|
| `p0.cli` | CLI bucket/object round-trip, cleanup and errors. |
| `p0.http` | Basic HTTP CRUD, headers and missing/empty objects. |
| `p0.restart` | Buckets, Unicode keys and metadata survive restart. |
| `p1.range` | Closed/open/bounded byte ranges remain correct after replacement. |
| `p1.conditional` | ETag/date validators, precedence and restart semantics. |
| `p1.multipart` | Upload lifecycle, stale retries, aborts, races and parameter errors. |
| `p1.listing` | Pagination, grouping, tokens across restart, list type and limits. |
| `p1.concurrency` | Coherent versions, no lost writes, progress and PUT/DELETE churn. |
| `p1.batch` | Atomic same-bucket batches, ordering, preconditions and concurrency. |
| `p1.histories` | Generated object/multipart/listing/restart/concurrent histories. |
| `p2.overwrite` | Interrupted PUTs publish coherently and recover from kills. |
| `p2.multipart` | Multipart publication survives crashes and cross-feature reads. |
| `p2.isolation` | Key identity, bucket isolation and traversal containment. |
| `p2.perf` | 128 MiB streaming PUT/GET/range stays within the server RSS cap. |
| `p2.batch` | Interrupted and acknowledged batches are all-or-none and clean up. |
| `p2.faults` | Full-disk writes fail cleanly, roll back and release space. |

## Frozen limits

| Limit | Value |
|---|---:|
| Streaming fixture | 128 MiB |
| Server high-water RSS cap | 96 MiB |
| Large PUT + GET + range deadline | 180 s |
| Stalled-upload progress deadline | 10 s |
| Individual request deadline | 60 s |
| Startup/readiness deadline | 15 s |
| Bounded crash trials | 6 |
| Maximum batch operations | 32 |
| Fault-test filesystem | 32 MiB |
| Oversized fault-test write | 48 MiB |

## Community leaderboard

The public page is built from open issues labeled `benchmark-result` and is
deployed by `.github/workflows/community-leaderboard.yml`. It reads issue JSON
only; local `runs/` and `results-opencode-bench-plusplus.csv` remain private.

```bash
./bench.py run --model provider/model
./bench.py backfill --run RUN_ID
./bench.py submit --run RUN_ID --print   # paste into the issue form
./bench.py submit --run RUN_ID --gh --repo knopkem/opencode-bench-plusplus
./bench.py site --issues issues.json --output docs
./bench.py moderate --issue N --hide
./bench.py moderate --issue N --show
```

The canonical format is in [`submissions/TEMPLATE.md`](submissions/TEMPLATE.md),
with the JSON schema and a filled local-model example under `submissions/`.
Submissions are self-reported unless a maintainer adds `verified`. `hidden`,
closing an issue or removing `benchmark-result` withdraws it from the page.

Local LLM results should include the provider/model reference, a concise
hardware line, quantization or parameter count when known, variant/thinking
state, quality, wall/model/work time, request/token metrics and retries. Wall
and model time remain hardware-dependent. The leaderboard uses quality first;
equal-quality, equally eligible runs tie-break on model time
(`TTFT + thinking + output`), not raw wall time, so model-chosen test timeouts
do not affect rank.

## Artifacts

Generated and ignored by git:

- `runs/<run_id>/` — workdir, logs, `results.json`, `score.json`, `report.md`
- `results-opencode-bench-plusplus.csv`
- `report-opencode-bench-plusplus.md`
- `opencode-bench-plusplus-leaderboard.html`
- `docs/` — generated public page

## Hidden-suite validation

```bash
cd tasks/locker/reference
go test ./...
go build -trimpath -o bin/locker ./cmd/locker
cd ../../..

python3 -m unittest discover -s tasks/locker/tests -p 'test_*.py'
python3 tasks/locker/tests/negative_controls.py \
  --binary tasks/locker/reference/bin/locker \
  --scratch /scratch
```

Use the pinned Linux image and a 32 MiB `/scratch` tmpfs for the complete
73-case suite, especially `p2.faults`; see `AGENTS.md` for the exact
invocation. Author-only `--family` runs are diagnostic and are never accepted
as submissions.

## Repository map

```text
bench.py                         harness, scoring and leaderboard
docker/locker.Dockerfile         Ubuntu 24.04 + Go + Python + OpenCode
tasks/locker/PROMPT.md           candidate-visible contract
tasks/locker/seed/               candidate-visible naive v0
tasks/locker/reference/          author-only complete implementation
tasks/locker/tests/              hidden suite, manifest, oracles and controls
submissions/                     public result schema, template and example
.github/                         issue form and community Pages workflow
tasks/locker/CALIBRATION.md      local-model validation evidence
tests/test_bench.py              harness metric/scoring regression tests
```

See `AGENTS.md` for invariants and validation gates. See
`HARD-TASK-V4-PLAN.md` and `HARD-TASK-PLAN.md` for historical design records.
