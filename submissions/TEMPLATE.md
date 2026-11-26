# Community result template

The public [opencode-bench-plusplus leaderboard](https://knopkem.github.io/opencode-bench-plusplus/)
is built from open GitHub issues labeled `benchmark-result`. Each issue must
contain exactly one fenced `json` block with
`"schema": "opencode-bench/result@1"`.

## Preferred: let the harness write it

```bash
./bench.py run --model provider/model
./bench.py backfill --run RUN_ID   # fill effort/token metrics if artifacts remain
./bench.py submit --run RUN_ID --print
# paste the output into the issue form, or:
./bench.py submit --run RUN_ID --gh --repo knopkem/opencode-bench-plusplus
```

`submit` reads `runs/<run_id>/score.json`, strips local artifact paths, adds the
benchmark suite/result fields, computes a score hash and validates the block before
printing or creating the issue. `--gh` updates the existing open issue for the
same `run_id` instead of posting a duplicate, preserving prose around the JSON
block. Use `--new` to force a new issue or `--issue N` to target one explicitly.

## Skeleton

For a manual submission, start with the exact current schema:

```bash
./bench.py submit --template
```

The unfilled skeleton intentionally fails `submit --check` because its
placeholders are not a real run. Fill every field from the actual run. Do not
invent timings, tokens, hardware
or model metadata; use `null` for values that were not captured. Set
`provider_type` to `local` for a local LLM and include a concise `hardware`
line, for example `"Apple M4 Pro / 48GB / LM Studio"` or
`"RTX 4090 24GB / Ryzen 9 7950X / 64GB DDR5"`.

Important benchmark values:

- `harness.suite` is `opencode-bench-plusplus`.
- The current internal manifest version is `suite_version: locker-v5` with
  `fixture_seed: 20261106`.
- `harness.hidden_tests` counts families: P0 3, P1 7, P2 6.
- Copy `harness.agent_image`, `agent_image_id`, `evaluator_image`,
  `evaluator_image_id` and `evaluator_suite_version` from `score.json` when
  they are available so the result can be tied to an evaluator-suite version.
- `run.counts` counts scored families: P0 3/3 is the gate, P1 7 and P2 5
  have seed-normalised headroom.
- `run.quality`, `run.eligible`, `run.gate_ok`, `run.regressions`,
  `run.result_valid`, `run.subcases` and `run.headroom` must all come from the
  same `score.json`. Include `run.integrity_violation`; `eligible` must be false
  when it is true.
- `run.model_time_s` must equal `ttft_s + think_s + output_s` when session
  timing is present; use `null` when it was not captured.
- Passing every subcase gives quality `1.0`; an unchanged seed gives `0.0`.
- `evidence.level` is `self-reported` unless a maintainer verifies the result.

## Validation and trust

```bash
./bench.py submit --check FILE   # validate an issue body or JSON block offline
```

CI re-parses every issue, checks the current benchmark manifest and fixed
denominators, validates result/gate consistency, and excludes malformed or
duplicate entries.

- `self-reported` is the default.
- `verified` means a maintainer checked the result; it is not a CI replay.
- Maintainers can add `hidden` to withdraw an entry without deleting it.

See [`schema.json`](schema.json) for the published schema and
[`examples/issue-1.json`](examples/issue-1.json) for a filled local-model
example.
