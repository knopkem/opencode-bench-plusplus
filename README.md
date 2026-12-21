# opencode-bench-plusplus

**How well can an AI coding model build a durable object store?**

opencode-bench-plusplus gives a model a naive Go object store, asks it to make
the documented storage and protocol contract true, and then scores the result
with a hidden black-box suite. It reports quality, speed, token use and other
useful metrics.

[View the community leaderboard](https://knopkem.github.io/opencode-bench-plusplus/) ·
[Submit a result](https://github.com/knopkem/opencode-bench-plusplus/issues/new?template=benchmark-result.yml)

## Related benchmarks

The OpenCode Bench suite has three difficulty tiers:

- **[opencode-bench](https://github.com/knopkem/opencode-bench)** — **lite**: build a browser app from a starter project.
- **[opencode-bench-plusplus](https://github.com/knopkem/opencode-bench-plusplus)** (this repo) — **medium**: make a Go object store durable and protocol-correct.
- **[opencode-bench-htj2k](https://github.com/knopkem/opencode-bench-htj2k)** — **hard**: optimise a pure-Rust HTJ2K codec for lossless encode/decode throughput.

There is no model list in this repo. `bench.py` reads the local `opencode`
configuration, so local providers such as LM Studio, llama.cpp and MLX appear
automatically with your own hardware and variants.

## Quick start

### 1. Install the prerequisites

- **Python 3.10+**
- **Docker** or **Podman**, running locally
- **OpenCode**, with at least one model configured

Check that Docker and OpenCode are ready:

```bash
docker info
opencode models
```

### 2. Check your setup

```bash
./bench.py check
```

This downloads the prebuilt benchmark images if they are missing. You do not
need to pull or build them yourself.

### 3. Run the benchmark

```bash
./bench.py run
```

Choose a provider and model when prompted. To skip the prompts, use a model
from `opencode models`:

```bash
./bench.py run --model provider/model
```

The benchmark builds the object store and runs the hidden suite automatically.
Results are saved under `runs/<run_id>/`; the run ID is printed in the
terminal.

## View the results

```bash
./bench.py report                 # Summary of all runs
./bench.py leaderboard            # Open the local leaderboard
./bench.py preview --run RUN_ID   # Run the built bin/locker server
./bench.py status                 # Check the newest run
```

The leaderboard is the easiest way to compare models. The report includes
failing subcase names, while each run directory contains its logs, scores and
generated workdir.

## Run tests

### Test a model

Running the benchmark is the full test:

```bash
./bench.py run --model provider/model
```

The model works in an isolated container. Its network is restricted to the
selected model provider and OpenCode infrastructure through a separate forwarding
proxy. TLS is not intercepted, so existing API keys and authenticated cloud-model
connections continue to work. Custom provider `baseURL` values, including LAN
model servers, are discovered from OpenCode configuration. If a
provider uses an additional API or authentication host, approve it explicitly:

```bash
./bench.py run --model provider/model --allow-host http://192.168.1.10:8080/v1
```

The option is repeatable and accepts URLs, hostnames, IP addresses, and explicit
ports. It does not disable the network policy. A model provider configured with
a loopback URL is routed through the trusted proxy to the host gateway, so the
OpenCode configuration does not need to be changed for the benchmark.
Requests denied by the proxy are recorded in `egress.log`; attempts to reach
evaluation sources make the run ineligible without discarding its test-quality
results. Direct connections have no route outside the internal network.

After the model finishes, the harness:

1. builds `bin/locker` from the workdir with no network;
2. runs the hidden black-box suite in a separate evaluator container with no
   network and a frozen 32 MiB fault-injection filesystem;
3. writes the score and report.

To build and test an existing run again without asking the model to redo its
work:

```bash
./bench.py rescore --run RUN_ID
```

### Test the benchmark itself

These regression tests check scoring and metrics. They need neither Docker nor
OpenCode:

```bash
python3 -m unittest discover -s tests
```

## Useful options

List the models available through your OpenCode configuration:

```bash
./bench.py models
./bench.py models --provider NAME
```

Run a specific reasoning variant, or every variant defined for a model:

```bash
./bench.py run --model provider/model --variant high
./bench.py run --model provider/model --variant all --keep-going
```

Repeat each run three times:

```bash
./bench.py run --model provider/model --reps 3
```

Use a different OpenCode configuration:

```bash
./bench.py run --model provider/model --config ~/.config/opencode
```

For every available option:

```bash
./bench.py --help
./bench.py run --help
```

## Understanding the score

The hidden suite is grouped by importance:

- **P0:** regression gate (CLI/HTTP round-trip and restart persistence)
- **P1:** protocol and interaction behavior
- **P2:** interrupted publication, isolation and resource behavior

Scoring is seed-normalised. P0 and every subcase the untouched seed already
passes are regression gates. Quality is the mean family credit over the P1/P2
families that still have headroom, so an unchanged seed scores `0.0` and a
perfect run scores `1.0`. A run is eligible when the result is valid, the
build succeeds, every P0 subcase passes, no seed-passing subcase regresses,
quality reaches at least 80%, and no evaluation-source integrity violation is
recorded.

Each run also records wall time, tokens, retries and an outcome such as
`complete`, `incomplete` or `timeout`. See `runs/<run_id>/score.json` for the
raw metrics and `runs/<run_id>/report.md` for a readable summary.

## Share a result

Create or update a GitHub issue for a run with the
[GitHub CLI](https://cli.github.com/):

```bash
./bench.py submit --run RUN_ID --gh
```

Or print the result and paste it into the
[submission form](https://github.com/knopkem/opencode-bench-plusplus/issues/new?template=benchmark-result.yml):

```bash
./bench.py submit --run RUN_ID --print
```

Submissions are checked before appearing on the community leaderboard. They
are self-reported unless a maintainer marks them as verified.

## What does the model build?

The task is **Locker**, a small local, single-node, S3-inspired object store
written in Go. The model starts with the same naive seed every time: direct
final-path writes, in-place metadata, no locking, ignored Range and
conditional headers, no multipart support and read-all uploads. It must
implement durability, concurrency, multipart state transitions, listings,
batching and streaming within frozen resource limits using only the Go
standard library.

The public task description is in
[`tasks/locker/PROMPT.md`](tasks/locker/PROMPT.md), and the frozen scoring
contract is in [`tasks/locker/manifest.json`](tasks/locker/manifest.json). The
acceptance suite runs separately and is not available to the model while it
works.

## Troubleshooting

- **`docker info` fails:** start Docker or Podman and try again.
- **No models are listed:** configure a provider in OpenCode first, then run
  `opencode models`.
- **An image cannot be downloaded:** check your network connection and access
  to `ghcr.io`, then run `./bench.py check` again.
- **Several runs are active:** use `--run RUN_ID` with `preview` and `rescore`
  so you select the right result. Avoid parallel runs on the same model
  provider, since they can distort timing.

## For maintainers

Build the public agent image after changing its Dockerfile:

```bash
./bench.py build
```

The evaluator image is built separately from the private test suite:

```bash
./bench.py build-eval --tests-dir PRIVATE_SUITE_DIR
```

See [MIGRATION.md](MIGRATION.md) for the image-release process and
[AGENTS.md](AGENTS.md) for repository conventions and validation requirements.
