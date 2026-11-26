# Migration Plan: Public Harness with a Separate Evaluator Image

Status: public history rewritten and force-pushed; private evaluator repository created; agent image published publicly; evaluator image published (package visibility flip remains an owner action)  
Date: 2026-11-26

## 0. Current implementation state

Implemented:

- `bench.py` uses separate agent/build and evaluator image configuration,
  defaults to the public GHCR `edge` images, supports `build-eval`, validates
  the evaluator manifest and the baked suite manifest, and records image
  provenance in scores and submissions.
- `docker/agent.Dockerfile` (formerly `docker/locker.Dockerfile`) remains the
  public agent/build recipe; the stale spriteforge `agent.Dockerfile`,
  `entrypoint.sh` and `serve.mjs` were removed.
- `docker/evaluator.Dockerfile` builds the private-suite evaluator layer from
  a named `tests` build context.
- The public scoring contract stays in the source tree at
  `tasks/locker/manifest.json` and `tasks/locker/seed-baseline.json`; the
  hidden suite implementation, reference, calibration notes, historical
  planning documents and raw detailed reports live in the private
  `knopkem/opencode-bench-plusplus-eval` repository. Its local checkout is the
  ignored `.private-eval/` directory inside this working tree, including the
  private evaluator-image workflow under `.github/workflows/`.
- `.github/workflows/agent-image.yml` publishes the public agent image.
- Public documentation, submission metadata and regression tests reflect the
  split.

Completed:

- The migration was committed and the public history was rewritten with
  `git-filter-repo` (46 commits parsed), verified for removed paths and
  distinctive hidden-suite content locally and against a fresh mirror of the
  remote, then force-pushed (`f69fd29` -> `a9a2417`).
- The private pre-rewrite bundle, ref map, old-to-new commit map and
  verification records are stored under `.private-eval/history/`.
- The GitHub audit found no pull requests, no releases, no leaked failure
  details in any of the 46 result issues, and only `github-pages` deployment
  artifacts.
- `ghcr.io/knopkem/opencode-bench-plusplus-agent:edge` was built and pushed
  by the Agent image workflow (multi-arch amd64+arm64, index digest
  `sha256:1b5653e3…22261eb`). The package inherited public visibility from the
  public repository; anonymous manifest access returns 200.
- `ghcr.io/knopkem/opencode-bench-plusplus-eval:edge` was built from
  `knopkem/opencode-bench-plusplus-eval`, passed the private reference gate in
  CI (73/73 subcases), and was pushed (multi-arch amd64+arm64, index digest
  `sha256:47f12de9…c077eb15`).
- Local validation passed: harness unit tests, `check` against both the local
  and the published GHCR images, oracle unit tests, reference 73/73 in the
  evaluator image, untouched-seed baseline match (15/73, no mismatches),
  rescore parity on a stored run, submission/site validation, actionlint, and
  a clean-clone smoke test.

Kept public deliberately: the locker manifest and seed baseline contain family
and subcase identifiers and seed pass/fail flags, not test logic or
assertions. The harness needs them for Docker-less scoring, submission
validation, reporting and leaderboard commands, and `check` verifies that the
evaluator image's baked manifest is byte-identical. The same information is
recoverable from the evaluator image in any case.

Still pending because it requires a repository-owner action:

1. Make the `opencode-bench-plusplus-eval` package public in the GitHub
   Packages web UI (the workflow token and the available personal tokens
   cannot manage user-package visibility; the package inherited private
   visibility from the private repository). Until then, pulling the evaluator
   image requires registry authentication. Treat the evaluator image as
   public-but-less-discoverable once flipped: anyone can inspect its layers
   and recover the suite.

## 1. Purpose and threat model

Migrate `opencode-bench-plusplus` to the same two-image architecture as
`opencode-bench` without publishing the current evaluation sources and
detailed run artifacts as ordinary GitHub files.

The primary goals are to:

- reduce the chance that LLMs discover evaluation tests through GitHub search,
  source-code crawls, or future source-code training corpora;
- prevent the agent container from reading evaluation tests during a run;
- avoid publishing new detailed test results, assertion failures and logs as
  easily crawled text;
- preserve convenient, reproducible, one-command scoring using publicly
  pullable container images.

This plan treats a public evaluator image as **scrape reduction, not
confidentiality**. Anyone can pull an OCI image and inspect its files and
layers. Deleting a file in a later Dockerfile layer does not remove it from
the image. A determined person or an agent with suitable network access can
therefore recover and republish the tests.

Note: the sibling `knopkem/opencode-bench` repository shared this repository's
development history until its own 2026-11-25 rewrite. Its **reachable** public
history is already clean (verified 2026-11-26: zero `tasks/locker` objects in
any reachable ref). However, GitHub still serves the pre-rewrite objects from
**both** repositories' object stores to anyone who knows the commit SHAs
(verified anonymously: `opencode-bench@0f6a8d0f…`,
`opencode-bench@2197966d…` and `opencode-bench-plusplus@f69fd291…` all return
the hidden suite over `raw.githubusercontent.com`). No force-push can remove
dangling objects; only a GitHub Support purge of unreachable objects and
cached views can. Until that purge completes, treat the v5 suite as exposed:
this migration removes the sources from reachable history and establishes the
private-source workflow for the next suite version. Author the next suite
privately rather than reusing the previously public assertions unchanged.

This plan assumes that publishing sanitized aggregate scores is acceptable.
Those scores and the public leaderboard remain crawlable. If no benchmark
results may be public at all, the public issue-based leaderboard must also be
disabled or moved behind access control. Neither `robots.txt`, `noai` metadata,
nor license terms can guarantee exclusion from training.

## 2. Target architecture

### Public source repository

Keep the following public:

- `bench.py`, `tasks/locker/PROMPT.md`, the task seed, and the public scoring
  contract (`tasks/locker/manifest.json`, `tasks/locker/seed-baseline.json`);
- public unit tests for the harness;
- the generic agent/build Dockerfile and the evaluator Dockerfile recipe;
- scoring, reporting, submission, and leaderboard code;
- sanitized aggregate results and community submission tooling.

Remove from the public source tree:

- `tasks/locker/tests/` (suite implementation, oracles, controls);
- `tasks/locker/reference/`;
- `tasks/locker/CALIBRATION.md` and `tasks/locker/NEGATIVE_CONTROLS.md`;
- the retired `tasks/spriteforge-lite/` task (its canonical private suite
  already lives in `knopkem/opencode-bench-eval`);
- historical planning documents (`HARD-TASK-PLAN.md`, `HARD-TASK-V4-PLAN.md`,
  `PLAN.md`, `M2-PLAN.md`);
- raw generated run artifacts and detailed hidden-test output.

### Private evaluation-source repository

The private repository `knopkem/opencode-bench-plusplus-eval` contains:

- the hidden locker suite and its trusted manifest/baseline copies;
- the reference implementation and its validation instructions;
- an evaluator Dockerfile and the suite release workflow;
- historical planning documents and the pre-rewrite history bundle;
- optionally, private official run artifacts and detailed reports.

The private repository is the source of truth for evaluation-source changes.
The public repository remains the source of truth for the harness, prompt,
seed, and scoring contract.

### Public agent image

Published as:

```text
ghcr.io/knopkem/opencode-bench-plusplus-agent:<version>
```

It contains OpenCode, the Go toolchain and Python. It must not contain hidden
tests, the reference implementation, run results, registry credentials, or
OpenCode credentials. Use this image for both the agent and application build
containers.

### Public evaluator image

Published as:

```text
ghcr.io/knopkem/opencode-bench-plusplus-eval:<suite-version>
```

Built in the private evaluation-source repository from a pinned agent-image
version. It copies the hidden suite into `/opt/opencode-bench/tests` and
includes a small `evaluator.json` manifest with the suite name, suite version,
source revision and expected P0/P1/P2 family counts. Use this image only after
the agent container has exited. Do not bake generated results into it.

Record the immutable evaluator image digest in each local score. Use
versioned, immutable tags for releases; `latest`/`edge` are convenience
aliases, not the value recorded for reproducibility.

## 3. Runtime flow

1. Pull or build the public agent image.
2. Start the agent container using only the agent image, the seed workdir and
   the required OpenCode configuration.
3. Stop and remove the agent container.
4. Build `bin/locker` using the agent image with no network.
5. Start the evaluator container using the evaluator image, with the workdir
   mounted read-only, a frozen 32 MiB `/scratch` tmpfs and the run directory
   mounted for output.
6. Run the suite with networking disabled, as the current evaluator does.
7. Write detailed artifacts only to the local, gitignored run directory.
8. Publish only explicitly sanitized aggregate submission data, if requested.

The evaluator container no longer needs a host `TESTS_DIR` bind mount. It
still receives no agent credentials and never mounts the agent workdir
read-write.

Image separation prevents accidental local filesystem discovery by the agent.
Runtime retrieval is additionally restricted by an internal-only agent network
and a separate non-TLS-terminating egress proxy. The proxy allows only the
selected model provider and required OpenCode infrastructure, so authenticated
cloud and LAN providers continue to work; custom auxiliary endpoints require an
explicit `--allow-host`. This does not make a public evaluator image confidential
to a determined person outside the sandbox. Use a private evaluator image or
trusted remote scoring service when that stronger guarantee is required.

## 4. Harness changes

Implemented in `bench.py`:

- `OPENCODE_BENCH_AGENT_IMAGE`/`--agent-image` and
  `OPENCODE_BENCH_EVAL_IMAGE`/`--eval-image`, with `--image` kept as a
  deprecated alias for `--agent-image`.
- `build` builds the agent image; `build-eval --tests-dir PRIVATE_SUITE_DIR`
  builds the evaluator image with suite-version/source-revision metadata and
  validates family/subcase counts against the frozen catalog.
- `run_tests()` uses the evaluator image and the suite baked into it at
  `/opt/opencode-bench/tests`; there is no host `TESTS_DIR` mount.
  `run`, `check` and `rescore` no longer require a local hidden-test checkout.
- `check` verifies both images (pulling missing public GHCR images), checks
  the agent image for evaluator contamination, validates the evaluator
  `evaluator.json` counts against `EXPECTED`, and compares the image's baked
  suite manifest with the public manifest.
- Run metadata, `score.json`, per-run reports and community submissions record
  the agent/evaluator image references, immutable identifiers and the
  evaluator suite version. The result schema remains
  `opencode-bench/result@1`; the new fields are optional and nullable.
- Commands that do not evaluate an app (`report`, `leaderboard`, `backfill`,
  `site`, submission validation) require neither image nor a private checkout.

## 5. Image build and release process

### Agent image workflow

`.github/workflows/agent-image.yml` builds only from the public build context,
runs the agent-image smoke and contamination checks, publishes a
multi-architecture versioned GHCR tag, and attempts to mark the package
public. It uses only `contents: read` and `packages: write`.

### Evaluator image workflow

`.private-eval/.github/workflows/evaluator-image.yml` lives in the private
evaluation-source repository. It pins the agent base image, builds the
evaluator image with the suite and manifest, verifies the baked manifest and
suite, runs the full suite against the private reference (expecting 73/73),
publishes a versioned multi-architecture image, and attempts to mark the
package public. It never sends the whole private repository to the Docker
daemon.

Publishing an image is effectively irreversible: deleting a tag does not
recover copies already pulled. Treat every evaluator release as public
disclosure to a determined inspector.

## 6. Results and public-data hygiene

The public repository ignores `runs/`, `.private-eval/`, raw CSV/report output
and generated `docs/`. Keep private:

- `results.json`, `test.log` and detailed failure/assertion output;
- raw per-run hidden-test reports and the raw-results directory in the private
  repository;
- private CI artifacts containing any of the above.

Public submissions may contain only the allowlisted aggregate fields: counts,
quality, eligibility, model/run metadata, image provenance and performance
metrics. Do not attach raw logs or detailed reports to public issues. Audit
existing public issues and prose around result blocks for accidentally
included failure details.

## 7. Required GitHub history prune and force-push

Removing the evaluation paths in new commits does not remove them from Git
history. Before treating the repository as migrated, prune those paths from
**all branches and tags**, then force-push the rewritten refs to GitHub.

### 7.1 Prepare and preserve a private backup

1. Confirm that the current suite and reference are safely stored in the
   private evaluation-source repository.
2. Create a private mirror backup and keep it outside any public build context
   or artifact directory:

   ```bash
   git clone --mirror https://github.com/knopkem/opencode-bench-plusplus.git \
     opencode-bench-plusplus-pre-prune.git
   ```

3. Make a separate mirror copy for the rewrite so the backup remains
   untouched. Record the pre-rewrite default-branch hashes privately.

The backup contains the exposed tests and results and must remain private.
Never push it back to the public remote as a recovery branch or tag.

### 7.2 Rewrite every branch and tag

Run `git-filter-repo` in the disposable mirror, removing at minimum:

```bash
git filter-repo --invert-paths \
  --path tasks/locker/tests \
  --path tasks/locker/reference \
  --path tasks/locker/CALIBRATION.md \
  --path tasks/locker/NEGATIVE_CONTROLS.md \
  --path tasks/spriteforge-lite \
  --path HARD-TASK-PLAN.md \
  --path HARD-TASK-V4-PLAN.md \
  --path PLAN.md \
  --path M2-PLAN.md \
  --path runs \
  --path results.csv \
  --path results.csv.lock \
  --path report.md \
  --path leaderboard.html \
  --path results-locker.csv \
  --path results-locker.csv.lock \
  --path report-locker.md \
  --path locker-leaderboard.html \
  --path results-opencode-bench-plusplus.csv \
  --path results-opencode-bench-plusplus.csv.lock \
  --path report-opencode-bench-plusplus.md \
  --path opencode-bench-plusplus-leaderboard.html \
  --path docs
```

Do not remove the public root `tests/` harness unit suite, the seed, the
public manifest/baseline, `submissions/`, or other source needed by the
rewritten public HEAD. Check the resulting tree and run the public unit tests
before pushing.

Retain the generated old-to-new commit map privately. Existing submissions and
`score.json` files may contain pre-rewrite `harness.commit` hashes; those
links will no longer resolve after the force-push. Account for this in result
validation and historical reports rather than silently treating those
submissions as fabricated. Do not rewrite public result metadata to imply that
an old run used a different harness revision.

### 7.3 Verify before and after the force-push

Before pushing, verify that no matching paths remain in any rewritten ref:

```bash
git log --all -- tasks/locker/tests tasks/locker/reference tasks/spriteforge-lite \
  HARD-TASK-PLAN.md HARD-TASK-V4-PLAN.md PLAN.md M2-PLAN.md
git rev-list --objects --all | grep -E 'tasks/locker/(tests|reference)|spriteforge|HARD-TASK|PLAN\.md|runs/|results[^/]*\.csv|report[^/]*\.md|leaderboard\.html|docs/'
```

Also scan historical blobs for distinctive evaluation content, since path
filtering does not remove tests that were copied to a different filename.

After local verification, force-push every rewritten branch and tag, restore
protections, fetch a fresh mirror from GitHub and repeat the checks against
the remote refs. Require fresh clones; old branches must never be pushed back
wholesale.

### 7.4 Clean up GitHub data not covered by force-push

A force-push rewrites normal Git refs, but it does not scrub every GitHub
object or product surface. Audit and handle separately:

- pull-request refs and open/closed PR contents;
- issue comments, attachments, and existing result prose;
- release notes, release assets, and releases attached to rewritten tags;
- Actions logs/artifacts and Pages deployments;
- container packages, package provenance, and old image tags;
- direct links to old commit SHAs and GitHub's cached/dangling objects.

History pruning does not erase existing forks, clones, external caches, prior
crawling, or training — including the locker suite copies already present in
the sibling repository's public history. Do not claim that old tests or old
results are secret again.

## 8. Documentation updates

The public documentation covers:

- anonymous pulling of both images;
- versioned agent/evaluator defaults and overrides;
- local agent-image builds versus private evaluator-source builds;
- the fact that evaluator tests are publicly recoverable from the image;
- the distinction between sanitized public scores and private raw artifacts;
- offline evaluator execution after images have been pulled;
- migration from the old `--image` option and local `TESTS_DIR` layout.

Reference-validation instructions moved to the private evaluation-source
repository. The documented P0/P1/P2 counts stay in sync with the public
manifest, the evaluator manifest and `EXPECTED`.

## 9. Validation plan

### Harness regression checks

Run from the public repository:

```bash
python3 -m py_compile bench.py
python3 -m unittest discover -s tests
./bench.py check
./bench.py submit --check submissions/examples/issue-1.json
./bench.py site --issues tests/fixtures/issues.json --output /tmp/site
./bench.py site --issues tests/fixtures/issues-invalid.json --output /tmp/site-bad --errors /tmp/errors.json
actionlint .github/workflows/*.yml
```

Also verify that `--dry-run` shows the agent image for agent/build commands
and the evaluator image only for the post-agent test command.

### Evaluator correctness

Using the private reference implementation:

- build the reference successfully;
- pass all 73 hidden subcases in the evaluator image with no network and the
  frozen 32 MiB `/scratch` tmpfs;
- pass the oracle unit tests and negative controls;
- confirm the untouched-seed result matches `seed-baseline.json`
  subcase-for-subcase (15/73 today);
- rescore the same saved workdir with the old and new evaluation paths and
  confirm identical results.

Treat any reference-suite flake as a test/image bug before release.

### Isolation and release checks

Verify that:

- the agent image contains no hidden suite or reference implementation;
- the agent container receives no evaluator files, evaluator credentials, or
  Docker socket;
- the evaluator image contains the expected suite and manifest but no
  reference or run results;
- the agent image can be pulled anonymously;
- a clean public clone can run the documented workflow without a private
  checkout;
- no public workflow uploads raw test artifacts;
- a sample end-to-end run and `rescore` record the evaluator digest and suite
  version correctly.

## 10. Rollout sequence

1. Create the private evaluation-source repository and copy the current suite
   and reference there without exposing new CI logs or artifacts.
2. Implement and review the two-image harness changes while the repository is
   still in its current visibility state.
3. Build release-candidate agent and evaluator images and complete all
   validation.
4. Execute the required all-branch/all-tag history prune and force-push,
   preserve the private commit map, and audit existing issues, PRs, releases,
   artifacts, and cached objects.
5. Publish versioned images and test anonymous pulls in a clean environment.
6. Update documentation and pin the public harness defaults to the validated
   image versions.
7. Run one clean-clone end-to-end smoke evaluation and compare it with the
   private pre-release result.
8. For subsequent suite changes, publish a new immutable evaluator version
   rather than mutating an existing release tag.

## 11. Rollback and future hardening

Before rollout, retain the private pre-prune mirror, its old-to-new commit
map, and known-good local images. If migration validation fails, restore the
previous single-image/local-mount workflow from the private mirror. Use the
pre-prune mirror only for private recovery; never force-push it back to the
public remote, because that would restore the removed tests and results. Do
not attempt to solve an accidental evaluator release merely by deleting its
tag.

If stronger protection becomes necessary later, migrate to a private evaluator
image with authenticated pulls, or return to private tests mounted only on
trusted evaluators. For official self-service scoring without distributing
tests at all, use a remote trusted scoring service instead.

## 12. Completion criteria

The migration is complete when:

- every publicly reachable branch and tag has been rewritten and verified to
  contain no evaluation-source or generated-result paths, including after a
  fresh mirror fetch from GitHub;
- historical submissions with pre-rewrite harness hashes remain interpretable
  via the private old-to-new commit map;
- agent and evaluator responsibilities use separate public images;
- no agent-visible local path contains the evaluator suite;
- all harness, reference, rescore-parity, and anonymous-pull checks pass;
- raw results remain private and only approved aggregate fields are published;
- image versions and evaluator provenance are recorded for reproducibility;
- documentation clearly states that public evaluator images reduce
  casual/source-corpus discovery but do not provide test secrecy or guarantee
  training exclusion.
