# AGENTS.md

**opencode-bench-plusplus** is the standalone public local-LLM benchmark for
OpenCode models. Its community leaderboard is active and is built from labeled
GitHub issues in this repository.

The hidden `locker` suite and reference implementation live only in the private
evaluator-source repository (`knopkem/opencode-bench-plusplus-eval`, checked
out locally at the ignored `.private-eval/`) and inside evaluator images.
`MIGRATION.md` records the split, the history rewrite and the release
procedure. The current `locker-v5` catalog extends operational-failure
recovery; the invariants below are the v5 catalog.

## Repository shape

- `bench.py` is the whole harness: run orchestration, Docker mounts, scoring,
  CSV/report/leaderboard generation and model selection. It is stdlib-only.
- `tasks/locker/seed/` is copied into each run and is what the model sees.
  `tasks/locker/PROMPT.md` is copied into the workdir as `PROMPT.md`.
- `tasks/locker/manifest.json` and `tasks/locker/seed-baseline.json` are the
  public scoring contract: the fixed family/subcase catalog and the frozen
  untouched-seed result used to normalise quality. The hidden suite
  implementation (`run.py`, oracles, state model, history generators,
  negative controls) and the reference implementation are **not** in this
  repository; they live in the private evaluator-source repository and inside
  the evaluator image at `/opt/opencode-bench/tests`. Keep the public
  manifest/baseline copies byte-identical to the private ones.
- `docker/agent.Dockerfile` builds the public agent/build image (Ubuntu 24.04
  + Go + Python + OpenCode). During agent runs, `docker/egress_proxy.py` is
  bind-mounted into a separate trusted sidecar: the agent has an internal-only
  network, while the sidecar allows exact provider/OpenCode host+port endpoints
  without terminating TLS. Do not replace this with proxy environment variables
  alone or a blanket `--network none`; the former is bypassable and the latter
  breaks authenticated cloud and LAN model providers.
- `docker/evaluator.Dockerfile` is the public recipe that adds the private suite
  to a separate evaluator image via a named `tests` build context.
- `submissions/` and `.github/` define the public issue schema/template and the
  GitHub Pages community leaderboard workflow. The Pages workflow needs
  `actions: read` in addition to `contents: read`, `issues: write`,
  `pages: write` and `id-token: write`: the deploy job polls for the
  eventually-consistent `github-pages` artifact and retries one failed
  `deploy-pages` attempt. Do not collapse build and deploy back into one job.
- `tests/test_bench.py` covers leaderboard metrics, benchmark scoring, image
  migration and community-submission validation.
- `runs/`, `results-opencode-bench-plusplus.csv`,
  `report-opencode-bench-plusplus.md`,
  `opencode-bench-plusplus-leaderboard.html`, `docs/` and `.private-eval/` are
  generated or private artifacts. Do not hand-edit per-run workdirs or
  generated reports; fix the source and regenerate. Never commit
  `.private-eval/`, raw run artifacts or detailed hidden-test output.

## Commands

Run from the repo root:

- `./bench.py build` — build/rebuild the public agent/build image.
- `./bench.py build-eval --tests-dir .private-eval/locker/tests` — build the
  evaluator image from the private suite checkout, with suite-version and
  source-revision metadata. Evaluator releases are built from the private
  evaluator-source repository.
- `./bench.py check` — validate prompt, seed, public manifest/baseline, frozen
  resource limits, image separation, the evaluator image's baked suite and the
  model config. Main preflight; pulls missing public GHCR images.
- `./bench.py run --model provider/model` — score one run.
  `--variant all --keep-going` runs every named variant, highest effort first.
  `--dry-run` prints Docker commands and writes no score.
- `./bench.py rescore --run RUN_ID` — rerun build + hidden tests on an existing
  `runs/<run_id>/workdir` with the current evaluator image.
- `./bench.py backfill --all` — recompute effort/token metrics from
  `agent.log` and `opencode-data/opencode.db`.
- `./bench.py report` / `./bench.py leaderboard` — benchmark-only local views.
- `./bench.py preview --run RUN_ID` — run the built `bin/locker` server.
- `./bench.py submit --run RUN_ID --print` — print a validated community JSON
  block. With `--gh --repo knopkem/opencode-bench-plusplus`, create or update its
  labeled issue.
- `./bench.py site --issues issues.json --output docs` — render the public page
  locally from issue JSON. CI runs this for GitHub Pages.
- `./bench.py moderate --issue N --hide| --show` — withdraw or restore a public
  issue entry.

The default image references are the public GHCR `edge` tags
(`ghcr.io/knopkem/opencode-bench-plusplus-agent` and
`ghcr.io/knopkem/opencode-bench-plusplus-eval`). `--agent-image`/`--eval-image`
and the `OPENCODE_BENCH_AGENT_IMAGE`/`OPENCODE_BENCH_EVAL_IMAGE` overrides are
for maintainers and local builds; `--image` is a deprecated alias for
`--agent-image`.

`docker info` must succeed for build/build-eval/run/check/rescore; `check` and
`models` also need the `opencode` CLI. `report`, `leaderboard`, `backfill` and
the unit tests need neither Docker nor `opencode` nor a private checkout.

Harness syntax check: `python3 -m py_compile bench.py`.
Metric/scoring regression tests: `python3 -m unittest discover -s tests`.

## Hidden-suite and scoring invariants

- `tasks/locker/manifest.json` is the public source of truth for the scoring
  contract: 16 families, P0 3 / P1 7 / P2 6 families, and 73 fixed subcases
  P0 8 / P1 42 / P2 23. The identical file is baked into the evaluator image;
  `check` compares them.
- `EXPECTED = {"P0": 3, "P1": 7, "P2": 6}` in `bench.py` counts **families**.
  Changing the catalog requires updating the public manifest, the private
  suite, `EXPECTED`, prompt, submission schema/template/example, issue form
  and docs together; earlier results become non-comparable.
- `tasks/locker/seed-baseline.json` records the untouched seed's pass/fail for
  every subcase. P0 is only an eligibility gate and is never scored. Every
  seed-passing subcase is a regression gate: losing one makes the run
  ineligible. Quality is the mean credit over the P1/P2 families that still
  have headroom, where a family's credit is passed seed-failing subcases /
  fixed seed-failing subcases. A family the seed passes completely is a gate
  and is not scored. A no-op run therefore has quality 0.0, not the seed's
  inherited passes. Regenerate the baseline when the seed or suite changes.
- Eligibility = valid suite result + successful build + every P0 subcase
  passed + no seed-passing subcase regressed + quality ≥ 0.80 + no recorded
  evaluation-source integrity violation.
- The runner writes `results.json` with schema
  `opencode-bench/locker-tests@1`, `suite_version: locker-v5`, the fixture seed
  and per-case durations/errors. `test_ok` is true only when all expected
  subcases pass.
- The hidden suite runs only inside the evaluator image against the built
  `bin/locker`, with `--network none`. It invokes the binary over HTTP and the
  CLI; it never imports packages or inspects the data format.
- The agent/build image and evaluator image are separate. The evaluator runs
  only after the agent exits and is never mounted into the agent container.
  Never copy the private suite or reference into the seed, `PROMPT.md`, the
  agent image, an agent workdir, or a public artifact.
- Community submissions carry the harness-produced `quality`, `eligible`,
  `gate_ok`, `regressions`, `result_valid`, `subcases`, `headroom` and
  agent/evaluator image provenance fields. Validate their consistency; never
  recompute seed-normalised quality from family counts alone.

## Seed / prompt / image coupling

- The seed is a naive Go v0: direct final-path writes, in-place metadata, no
  locking, ignored Range/conditional headers, 501 multipart, simple listing and
  read-all uploads. It must build and pass all P0 subcases while remaining
  ineligible. Its measured challenge baseline is recorded privately in
  `.private-eval/history/HARD-TASK-PLAN.md` and `.private-eval/locker/CALIBRATION.md`;
  do not turn it into the reference.
- All graded behavior and the exact frozen limits belong in
  `tasks/locker/PROMPT.md`: 128 MiB stream fixture, 96 MiB server `VmHWM` cap,
  180 s large-workload deadline, 10 s progress deadline, 60 s request deadline,
  15 s startup deadline, 6 bounded crash trials, 32 batch operations,
  33,554,432-byte fault filesystem and 50,331,648-byte oversized write.
- Go standard library only. No new dependencies, no Node/Playwright, no
  network at build or test time.
- The agent image pins Ubuntu 24.04, OpenCode 2.6.6 and the distro Go
  toolchain. Host preflight requires OpenCode >= 2.0 (v1 is unsupported).
  Changing the Go image requires rebuilding and rerunning the reference.
- `.dockerignore` must exclude `.private-eval/`, historical evaluator paths,
  run directories and generated result files from every public image build
  context. `docker/evaluator.Dockerfile` uses a named `tests` build context
  supplied by the private evaluator repository.

## Validating changes

- Hidden-suite and reference validation happen in the private evaluator-source
  repository: build the evaluator image from the private suite, then run it
  against the private reference. The exact commands are in that repository's
  README. Expect 73/73 subcases; oracle unit tests, negative controls and the
  seed-baseline comparison live there too.
- The public scoring contract (`tasks/locker/manifest.json`,
  `seed-baseline.json`) must stay byte-identical to the private copies;
  `check` fails when the evaluator image's baked manifest drifts.
- Repeated crash/concurrency diagnostic runs are a release gate. A flaky run is
  an evaluator bug, not a model failure.
- For harness changes: `./bench.py check`,
  `python3 -m unittest discover -s tests`, and a rescore against the reference.
  For submission changes, also validate `submissions/examples/issue-1.json` and
  render `tests/fixtures/issues.json` through `bench.py site` before pushing.
- Also validate the two-image flow: `--dry-run` must show the agent image for
  agent/build commands and the evaluator image only for the post-agent test
  command, and `actionlint .github/workflows/*.yml` must pass.

## Effort metrics

- `ttft_s`, `think_s`, `output_s`, `tool_s` and `other_s` are sums across all
  assistant requests, not per-request values. TTFT covers queueing, prefill and
  any unstreamed reasoning. `model_time_s = ttft_s + think_s + output_s`
  excludes tool execution, provider retries and startup/gaps; it is the
  leaderboard speed tie-breaker.
- Token fields are cumulative across steps and include cache reads/writes.
  `total_tokens` can exceed the context window without compaction. Use
  `max_request_tokens` / `mean_request_tokens` for per-request size.
- `backfill` reconstructs effort metrics from `agent.log` and
  `opencode-data/opencode.db`; runs without a persisted DB have
  `metrics_source=log` and no timing reconstruction.
- Provider errors/retries are not model generation. They are excluded from
  think/output/tokens/tok/s and counted in `retries`/`retry_s`, but remain in
  wall time.
- `gen_tokens_per_s` is aggregate successful output+reasoning over
  think+output; the median is the robust display value.
- `self_test_s` is classified shell time for `go test`, `go build`,
  `scripts/smoke.py` and similar self-tests. `build_tool_s` separately covers
  `go build`/`go vet`. `wall_ex_self_test_s = wall_s - self_test_s`.

## Operational gotchas

- Parallel `run` processes are safe only across different providers/models.
  Same-model shells contend for the model server and inflate `wall_s`.
- Crash tests use `SIGKILL`; they check process-kill recovery, not power-loss
  durability or fsync ordering. Do not describe them as power-loss tests.
- Faults cases need `--tmpfs /scratch` (`run_tests` adds it); running them
  without a scratch filesystem exits 3 by design.
- `watchdog: exit` alone is not success. Interpret `outcome`, `COMPLETION.md`,
  `files_changed`, `results.json` and the family credits.
- The leaderboard ranks by quality alone (score = quality × 100, ×0.75 if
  ineligible, 0 if quality 0), then eligibility. `model_time_s` breaks ties
  between otherwise equal runs, then compactions; runs without session timing
  rank after timed runs rather than falling back to raw wall time. Total wall
  time is informational; compactions break exact model-time ties.
- Model selection, variants, thinking and API keys come from the user's local
  OpenCode config, not this repo. Do not add model lists or credentials here.
  Agent egress is resolved separately for each selected provider from its
  effective `baseURL` and models.dev metadata; `--allow-host` is the explicit
  escape hatch for auxiliary API/authentication endpoints, not an unrestricted-
  network switch.
