"""Regression tests for the metric and leaderboard fixes.

Run with: python3 -m unittest discover -s tests
"""

from __future__ import annotations

import contextlib
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import bench  # noqa: E402


def _issue_row(
    run_id: str,
    *,
    wall: float,
    work: float,
    quality: float,
    eligible: bool,
    model_time: float | None = None,
    compactions: int = 0,
) -> dict:
    return {
        "run_id": run_id,
        "model": "test/model",
        "provider": "test",
        "wall_s": wall,
        "wall_ex_self_test_s": work,
        "model_time_s": model_time,
        "quality": quality,
        "eligible": eligible,
        "compactions": compactions,
    }


class LeaderboardTests(unittest.TestCase):
    def test_quality_first_ranking_with_model_time_tiebreak(self) -> None:
        rows = [
            _issue_row("fast-failed", wall=10, work=10, quality=0.0, eligible=False),
            _issue_row(
                "eligible-fast-model",
                wall=200,
                work=200,
                model_time=100.0,
                quality=1.0,
                eligible=True,
            ),
            _issue_row(
                "eligible-fast-wall",
                wall=100,
                work=50,
                model_time=200.0,
                quality=1.0,
                eligible=True,
            ),
            _issue_row(
                "eligible-unknown-time",
                wall=5,
                work=5,
                quality=1.0,
                eligible=True,
            ),
            _issue_row("ineligible-fast", wall=20, work=20, quality=1.0, eligible=False),
            _issue_row("lower-quality", wall=50, work=50, quality=0.99, eligible=True),
        ]
        entries = bench.leaderboard_entries(rows)
        by_id = {entry["row"]["run_id"]: entry for entry in entries}

        # Score is quality on a 0-100 scale; speed and compactions never
        # contribute to it.
        self.assertAlmostEqual(
            by_id["eligible-fast-model"]["score_total"], 100.0, places=6
        )
        self.assertAlmostEqual(
            by_id["eligible-fast-wall"]["score_total"], 100.0, places=6
        )
        self.assertAlmostEqual(by_id["lower-quality"]["score_total"], 99.0, places=6)
        # A zero-quality run keeps zero score even though it was fastest.
        self.assertAlmostEqual(by_id["fast-failed"]["score_total"], 0.0, places=6)
        # Ineligible runs keep only the penalty fraction of their score.
        self.assertAlmostEqual(by_id["ineligible-fast"]["score_total"], 75.0, places=6)

        # Ranking is quality-first; model time, not arbitrary shell/test wall
        # time, breaks ties. Runs without timing data rank after timed runs.
        self.assertEqual(
            [entry["row"]["run_id"] for entry in entries],
            [
                "eligible-fast-model",
                "eligible-fast-wall",
                "eligible-unknown-time",
                "ineligible-fast",
                "lower-quality",
                "fast-failed",
            ],
        )


class AgentRunTests(unittest.TestCase):
    def test_prompt_requires_exact_pid_cleanup(self) -> None:
        prompt = (ROOT / "tasks/locker/PROMPT.md").read_text(encoding="utf-8")
        self.assertIn("Never use `pkill -f`", prompt)
        self.assertIn('kill "$pid"', prompt)
        self.assertIn("the agent itself", prompt)

    def test_agent_exit_code_is_preserved(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        with tempfile.TemporaryDirectory() as temp:
            run_dir = Path(temp)
            workdir = run_dir / "workdir"
            workdir.mkdir()
            args = SimpleNamespace(
                engine="docker",
                image="test-image",
                variant=None,
                agent=None,
                pure=False,
                dry_run=False,
                timeout=60,
                idle_timeout=60,
            )
            process = mock.Mock(returncode=143)
            process.poll.return_value = 143
            with mock.patch.object(bench.subprocess, "Popen", return_value=process):
                result = bench.start_agent(
                    "test/model",
                    run_dir,
                    workdir,
                    run_dir / "opencode-data",
                    run_dir,
                    env_names=set(),
                    args=args,
                )

        self.assertFalse(result["agent_ok"])
        self.assertEqual(result["agent_exit_code"], 143)


class SessionMetricTests(unittest.TestCase):
    def _write_db(self, path: Path) -> None:
        connection = sqlite3.connect(path)
        connection.execute(
            "create table session_message ("
            "type text, seq integer, time_created integer, data text)"
        )
        rows = [
            ("user", 1, 0, {"time": {"created": 0}}),
            (
                "assistant",
                2,
                1000,
                {
                    "time": {"created": 1000, "streamed": 2000, "completed": 2100},
                    "tokens": {
                        "input": 10,
                        "output": 100,
                        "reasoning": 0,
                        "cache": {"read": 0, "write": 0},
                    },
                    "content": [
                        {
                            "type": "reasoning",
                            "time": {"created": 1200, "completed": 1500},
                        },
                        {
                            "type": "tool",
                            "name": "shell",
                            "state": {
                                "input": {"command": "go test ./..."},
                                "content": [{"type": "text", "text": "1 failed"}],
                                "metadata": {"exit": 0},
                            },
                            "time": {"created": 1500, "ran": 1600, "completed": 2000},
                        },
                    ],
                },
            ),
            (
                "assistant",
                3,
                3000,
                {
                    "time": {"created": 3000, "streamed": 4000, "completed": 4100},
                    "tokens": {
                        "input": 0,
                        "output": 50,
                        "reasoning": 0,
                        "cache": {"read": 0, "write": 0},
                    },
                    "content": [
                        {
                            "type": "reasoning",
                            "time": {"created": 3200, "completed": 3500},
                        },
                        {
                            "type": "tool",
                            "name": "shell",
                            "state": {"input": {"command": "go vet ./..."}},
                            "time": {"created": 3500, "ran": 3600, "completed": 3900},
                        },
                    ],
                },
            ),
            (
                "assistant",
                4,
                5000,
                {
                    "time": {"created": 5000, "streamed": 6000, "completed": 6100},
                    "finish": "error",
                    "error": {
                        "type": "provider.invalid-output",
                        "message": "stream ended without finish_reason",
                    },
                    "tokens": {},
                    "content": [
                        {
                            "type": "reasoning",
                            "time": {"created": 5100, "completed": 6000},
                        }
                    ],
                },
            ),
        ]
        for message_type, seq, created, data in rows:
            connection.execute(
                "insert into session_message values (?, ?, ?, ?)",
                (message_type, seq, created, json.dumps(data)),
            )
        connection.commit()
        connection.close()

    def test_retry_is_excluded_from_generation_time(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            data_dir = Path(temp) / "opencode-data"
            data_dir.mkdir()
            self._write_db(data_dir / "opencode.db")
            metrics = bench.read_session_metrics(data_dir, 10.0)

        self.assertTrue(metrics["available"])
        self.assertEqual(metrics["assistant_steps"], 2)
        self.assertEqual(metrics["retries"], 1)
        self.assertAlmostEqual(metrics["retry_s"], 1.1, places=6)
        self.assertAlmostEqual(metrics["think_s"], 0.6, places=6)
        self.assertAlmostEqual(metrics["output_s"], 1.0, places=6)
        self.assertAlmostEqual(metrics["self_test_s"], 0.4, places=6)
        self.assertEqual(metrics["self_test_runs"], 1)
        self.assertEqual(metrics["self_test_failures"], 1)
        self.assertAlmostEqual(metrics["build_tool_s"], 0.3, places=6)

    def test_compute_metrics_derives_model_time(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            data_dir = Path(temp) / "opencode-data"
            data_dir.mkdir()
            self._write_db(data_dir / "opencode.db")
            metrics = bench.compute_metrics(
                Path(temp) / "agent.log", data_dir, 10.0
            )

        self.assertEqual(metrics["metrics_source"], "db")
        self.assertAlmostEqual(metrics["model_time_s"], 2.0, places=6)

    def test_compute_metrics_leaves_model_time_unknown_without_db(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            data_dir = Path(temp) / "opencode-data"
            metrics = bench.compute_metrics(
                Path(temp) / "agent.log", data_dir, 10.0
            )

        self.assertIsNone(metrics["model_time_s"])

    def test_agent_usage_median_tok_s(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / "agent.log"
            events = [
                {"type": "step_start", "timestamp": 0, "part": {"messageID": "a"}},
                {
                    "type": "step_finish",
                    "timestamp": 1000,
                    "part": {
                        "messageID": "a",
                        "tokens": {"output": 100, "input": 0, "cache": {}},
                    },
                },
                {"type": "step_start", "timestamp": 2000, "part": {"messageID": "b"}},
                {
                    "type": "step_finish",
                    "timestamp": 3000,
                    "part": {
                        "messageID": "b",
                        "tokens": {"output": 50, "input": 0, "cache": {}},
                    },
                },
            ]
            log.write_text(
                "\n".join(json.dumps(event) for event in events) + "\n",
                encoding="utf-8",
            )
            usage = bench.read_agent_usage(log)

        self.assertEqual(usage["steps"], 2)
        self.assertAlmostEqual(usage["gen_tokens_per_s_median"], 75.0, places=6)


class BenchmarkSubmissionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.manifest = bench.load_locker_manifest()
        self.baseline = bench.load_seed_baseline(self.manifest)

    def _all_pass_tests(self) -> dict[str, dict[str, bool]]:
        return {
            family["id"]: {case: True for case in family["cases"]}
            for family in self.manifest["families"]
        }

    def _meta_from_score(self, tests: dict[str, dict[str, bool]]) -> dict:
        score = bench.score_run(
            tests,
            {"build_ok": True},
            goal="quality",
            manifest=self.manifest,
            baseline=self.baseline,
        )
        return {
            "run_id": "20261108T120000Z-local-test-default-r1",
            "timestamp": "20261108T120000Z",
            "model": "local/test-model",
            "provider": "local",
            "variant": "default",
            "thinking": "unknown",
            "reasoning_effort": None,
            "wall_s": 1200.0,
            "compactions": 0,
            "outcome": "complete",
            "steps": 40,
            "counts": score["counts"],
            "families": score["families"],
            "tier_cases": bench.tier_case_counts(score),
            "subcases": score["subcases"],
            "headroom": score["headroom"],
            "gate_ok": score["gate_ok"],
            "regressions": score["regressions"],
            "result_valid": score["result_valid"],
            "quality": score["quality"],
            "eligible": score["eligible"],
            "fatal": score["fatal"],
            "build_ok": True,
            "typecheck_ok": True,
            "test_ok": score["test_ok"] if "test_ok" in score else score["eligible"],
            "self_test_runs": 0,
            "self_test_failures": 0,
        }

    def test_provider_type_classification(self) -> None:
        self.assertEqual(bench.provider_type_of("strata/model"), "local")
        self.assertEqual(bench.provider_type_of("lmstudio/model"), "local")
        self.assertEqual(bench.provider_type_of("custom-local/model"), "local")
        self.assertEqual(bench.provider_type_of("deepseek/model"), "cloud")

    def test_submission_totals_match_seed_baseline(self) -> None:
        totals = bench.locker_submission_totals(self.manifest, self.baseline)
        self.assertEqual(
            totals["counts"],
            {
                "P0": {"pass": 0, "total": 3},
                "P1": {"pass": 0, "total": 7},
                "P2": {"pass": 0, "total": 5},
            },
        )
        self.assertEqual(totals["subcases"], {"pass": 0, "total": 65})
        self.assertEqual(totals["headroom"], {"pass": 0, "total": 58})

    def test_all_pass_submission_validates(self) -> None:
        submission = bench.submission_from_score(self._meta_from_score(self._all_pass_tests()))
        errors = bench.validate_submission(submission)
        self.assertEqual(errors, [])
        self.assertEqual(submission["run"]["quality"], 1.0)
        self.assertTrue(submission["run"]["eligible"])
        self.assertTrue(submission["run"]["test_ok"])

    def test_inconsistent_model_time_is_rejected(self) -> None:
        submission = bench.submission_from_score(self._meta_from_score(self._all_pass_tests()))
        submission["run"]["ttft_s"] = 10.0
        submission["run"]["think_s"] = 20.0
        submission["run"]["output_s"] = 30.0
        submission["run"]["model_time_s"] = 70.0
        errors = bench.validate_submission(submission)
        self.assertIn("run.model_time_s must equal ttft_s + think_s + output_s", errors)

    def test_noop_submission_is_not_eligible(self) -> None:
        submission = bench.submission_from_score(self._meta_from_score(self.baseline))
        errors = bench.validate_submission(submission)
        self.assertEqual(errors, [])
        self.assertEqual(submission["run"]["quality"], 0.0)
        self.assertFalse(submission["run"]["eligible"])
        self.assertFalse(submission["run"]["test_ok"])

    def test_partial_p0_family_credit_is_preserved(self) -> None:
        meta = self._meta_from_score(self._all_pass_tests())
        first_p0 = next(family for family in meta["families"] if family["tier"] == "P0")
        first_p0["passed"] = first_p0["total"] - 1
        meta["fatal"] = 1
        meta["gate_ok"] = False
        meta["eligible"] = False
        meta["test_ok"] = False
        submission = bench.submission_from_score(meta)
        self.assertEqual(submission["run"]["counts"]["P0"], {"pass": 2, "total": 3})
        self.assertEqual(bench.validate_submission(submission), [])

    def test_inconsistent_eligibility_is_rejected(self) -> None:
        submission = bench.submission_from_score(self._meta_from_score(self._all_pass_tests()))
        submission["run"]["quality"] = 0.6
        errors = bench.validate_submission(submission)
        self.assertIn("run.eligible does not match benchmark result/gate fields", errors)

    def test_cloud_provider_is_rejected(self) -> None:
        submission = bench.submission_from_score(self._meta_from_score(self._all_pass_tests()))
        submission["model"]["provider_type"] = "cloud"
        errors = bench.validate_submission(submission)
        self.assertIn("model.provider_type must be local for opencode-bench-plusplus", errors)

    def test_fixture_example_validates(self) -> None:
        issues = json.loads((ROOT / "tests/fixtures/issues.json").read_text())
        data, errors = bench.extract_result_block(issues[0]["body"])
        self.assertIsNotNone(data)
        self.assertEqual(errors, [])
        self.assertEqual(bench.validate_submission(data), [])


class BenchmarkScoringTests(unittest.TestCase):
    def setUp(self) -> None:
        self.manifest = bench.load_locker_manifest()

    def all_pass(self) -> dict[str, dict[str, bool]]:
        return {
            family["id"]: {case: True for case in family["cases"]}
            for family in self.manifest["families"]
        }

    def test_manifest_matches_family_counts(self) -> None:
        self.assertEqual(
            {tier: sum(1 for f in self.manifest["families"] if f["tier"] == tier)
             for tier in bench.EXPECTED},
            bench.EXPECTED,
        )

    def _run_tests_with(self, returncode: int, failing: bool) -> dict:
        import json
        import tempfile
        from pathlib import Path
        from unittest import mock

        result = {
            "schema": "opencode-bench/locker-tests@1",
            "suite_version": self.manifest["suite_version"],
            "seed": self.manifest["seed"],
            "diagnostic": False,
            "tests": [
                {
                    "id": f["id"],
                    "title": f["title"],
                    "cases": [
                        {"id": c, "ok": not (failing and f["id"] == "p1.range"), "duration": 0, "error": None}
                        for c in f["cases"]
                    ],
                }
                for f in self.manifest["families"]
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            (run_dir / "results.json").write_text(json.dumps(result))

            def fake(*args, **kwargs):
                (run_dir / "results.json").write_text(json.dumps(result))
                return mock.Mock(returncode=returncode)

            with mock.patch.object(bench, "run_command", fake):
                return bench.run_tests(
                    run_dir,
                    run_dir,
                    engine="docker",
                    evaluator_image="x",
                    dry_run=False,
                    manifest=self.manifest,
                )

    def test_abnormal_exit_is_not_admitted(self) -> None:
        self.assertTrue(self._run_tests_with(0, False)["result_valid"])
        self.assertTrue(self._run_tests_with(1, True)["result_valid"])
        self.assertFalse(self._run_tests_with(137, False)["result_valid"])
        self.assertFalse(self._run_tests_with(1, False)["result_valid"])
        missing_scratch = self._run_tests_with(3, False)
        self.assertFalse(missing_scratch["result_valid"])
        self.assertIn("scratch", missing_scratch["error"])

    def test_fractional_family_credit(self) -> None:
        tests = self.all_pass()
        tests["p1.range"]["bounds"] = False
        score = bench.score_run(
            tests, {"build_ok": True}, goal="quality", manifest=self.manifest
        )
        range_family = next(f for f in score["families"] if f["id"] == "p1.range")
        self.assertAlmostEqual(range_family["credit"], 0.75, places=6)
        # p2.overwrite is saturated by the seed and is a gate, not a scored family.
        self.assertEqual(score["counts"]["P2"]["total"], 5)
        self.assertAlmostEqual(score["quality"], (11 + 0.75) / 12, places=6)
        self.assertEqual(score["headroom"]["total"], 58)
        self.assertEqual(score["fatal"], 0)
        self.assertTrue(score["eligible"])

    def test_seed_baseline_scores_zero(self) -> None:
        baseline = bench.load_seed_baseline(self.manifest)
        score = bench.score_run(
            baseline, {"build_ok": True}, goal="quality", manifest=self.manifest
        )
        self.assertAlmostEqual(score["quality"], 0.0, places=6)
        self.assertEqual(score["headroom"], {"pass": 0, "total": 58})
        self.assertEqual(score["regressions"], 0)
        self.assertTrue(score["gate_ok"])
        self.assertFalse(score["eligible"])
        self.assertEqual(score["subcases"], {"pass": 7, "total": 65})

    def test_saturated_family_is_a_gate(self) -> None:
        tests = self.all_pass()
        score = bench.score_run(
            tests, {"build_ok": True}, goal="quality", manifest=self.manifest
        )
        overwrite = next(f for f in score["families"] if f["id"] == "p2.overwrite")
        self.assertFalse(overwrite["scored"])
        self.assertEqual(overwrite["headroom"], 0)

    def test_baseline_regression_blocks_eligibility(self) -> None:
        tests = self.all_pass()
        tests["p2.overwrite"]["acknowledged"] = False
        score = bench.score_run(
            tests, {"build_ok": True}, goal="quality", manifest=self.manifest
        )
        self.assertAlmostEqual(score["quality"], 1.0, places=6)
        self.assertEqual(score["regressions"], 1)
        self.assertFalse(score["gate_ok"])
        self.assertFalse(score["eligible"])

    def test_seed_baseline_matches_manifest(self) -> None:
        baseline = bench.load_seed_baseline(self.manifest)
        for family in self.manifest["families"]:
            self.assertEqual(set(baseline[family["id"]]), set(family["cases"]))
        passed = sum(
            1 for cases in baseline.values() for ok in cases.values() if ok
        )
        self.assertEqual(passed, 15)

    def test_seed_baseline_rejects_missing_case(self) -> None:
        data = json.loads(bench.SEED_BASELINE_PATH.read_text(encoding="utf-8"))
        first = self.manifest["families"][0]
        del data["families"][first["id"]][first["cases"][0]]
        _, error = bench.validate_seed_baseline(data, self.manifest)
        self.assertIsNotNone(error)
        self.assertIn("case ids", error or "")

    def test_p0_gates_eligibility(self) -> None:
        tests = self.all_pass()
        tests["p0.cli"]["roundtrip"] = False
        score = bench.score_run(
            tests, {"build_ok": True}, goal="quality", manifest=self.manifest
        )
        self.assertEqual(score["fatal"], 1)
        self.assertAlmostEqual(score["quality"], 1.0, places=6)
        self.assertFalse(score["eligible"])
        self.assertNotIn("P0", score["counts"])

    def test_fixed_denominator_for_missing_cases(self) -> None:
        tests = self.all_pass()
        tests["p1.range"] = {"closed": True}
        score = bench.score_run(
            tests, {"build_ok": True}, goal="quality", manifest=self.manifest
        )
        range_family = next(f for f in score["families"] if f["id"] == "p1.range")
        self.assertEqual(range_family["total"], 4)
        self.assertEqual(range_family["passed"], 1)
        self.assertAlmostEqual(range_family["credit"], 0.25, places=6)

    def test_quality_below_threshold_is_ineligible(self) -> None:
        tests = {family["id"]: {} for family in self.manifest["families"]}
        score = bench.score_run(
            tests, {"build_ok": True}, goal="quality", manifest=self.manifest
        )
        self.assertAlmostEqual(score["quality"], 0.0, places=6)
        self.assertFalse(score["eligible"])

    def _result(self) -> dict:
        tests = []
        for family in self.manifest["families"]:
            tests.append(
                {
                    "id": family["id"],
                    "title": family["title"],
                    "cases": [
                        {"id": case, "ok": True, "duration": 0.1, "error": None}
                        for case in family["cases"]
                    ],
                }
            )
        return {
            "schema": bench.LOCKER_TEST_SCHEMA,
            "suite_version": self.manifest["suite_version"],
            "seed": self.manifest["seed"],
            "diagnostic": False,
            "tests": tests,
        }

    def test_valid_result_parses(self) -> None:
        parsed, error = bench.validate_locker_result(self._result(), self.manifest)
        self.assertIsNone(error)
        self.assertEqual(
            sum(len(cases) for cases in parsed.values()),
            sum(len(f["cases"]) for f in self.manifest["families"]),
        )

    def test_diagnostic_result_is_rejected(self) -> None:
        data = self._result()
        data["diagnostic"] = True
        parsed, error = bench.validate_locker_result(data, self.manifest)
        self.assertIsNone(parsed)
        self.assertIn("diagnostic", error)

    def test_duplicate_and_unknown_case_ids_are_rejected(self) -> None:
        data = self._result()
        data["tests"][0]["cases"].append(dict(data["tests"][0]["cases"][0]))
        parsed, error = bench.validate_locker_result(data, self.manifest)
        self.assertIsNone(parsed)
        self.assertIn("duplicate", error)

        data = self._result()
        data["tests"][0]["cases"][0]["id"] = "not-a-real-case"
        parsed, error = bench.validate_locker_result(data, self.manifest)
        self.assertIsNone(parsed)
        self.assertIn("unknown", error)

    def test_wrong_suite_version_and_title_are_rejected(self) -> None:
        data = self._result()
        data["suite_version"] = "other"
        self.assertIsNone(bench.validate_locker_result(data, self.manifest)[0])

        data = self._result()
        data["tests"][0]["title"] = "[P0][cli] changed"
        self.assertIsNone(bench.validate_locker_result(data, self.manifest)[0])


class ImageMigrationTests(unittest.TestCase):
    def test_missing_public_image_is_pulled(self) -> None:
        with (
            mock.patch.object(bench, "image_exists", return_value=False),
            mock.patch.object(bench.subprocess, "run") as run,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            run.return_value = mock.Mock(returncode=0)
            self.assertTrue(bench.ensure_image("docker", bench.PUBLIC_AGENT_IMAGE))

        run.assert_called_once_with(
            ["docker", "pull", bench.PUBLIC_AGENT_IMAGE], check=False
        )

    def test_missing_custom_image_is_not_pulled_automatically(self) -> None:
        with (
            mock.patch.object(bench, "image_exists", return_value=False),
            mock.patch.object(bench.subprocess, "run") as run,
        ):
            self.assertFalse(bench.ensure_image("docker", "local-agent:test"))

        run.assert_not_called()

    def test_existing_image_is_not_pulled(self) -> None:
        with (
            mock.patch.object(bench, "image_exists", return_value=True),
            mock.patch.object(bench.subprocess, "run") as run,
        ):
            self.assertTrue(bench.ensure_image("docker", bench.PUBLIC_AGENT_IMAGE))

        run.assert_not_called()

    def test_default_images_are_public_ghcr_references(self) -> None:
        parser = bench.make_parser()
        args = parser.parse_args(["run", "--model", "provider/model"])
        old_agent_default = bench.DEFAULT_AGENT_IMAGE
        old_eval_default = bench.DEFAULT_EVAL_IMAGE
        bench.DEFAULT_AGENT_IMAGE = bench.PUBLIC_AGENT_IMAGE
        bench.DEFAULT_EVAL_IMAGE = bench.PUBLIC_EVAL_IMAGE
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                bench.resolve_image_args(parser, args)
        finally:
            bench.DEFAULT_AGENT_IMAGE = old_agent_default
            bench.DEFAULT_EVAL_IMAGE = old_eval_default

        self.assertEqual(args.agent_image, bench.PUBLIC_AGENT_IMAGE)
        self.assertEqual(args.eval_image, bench.PUBLIC_EVAL_IMAGE)

    def test_image_defaults_and_legacy_alias(self) -> None:
        parser = bench.make_parser()
        args = parser.parse_args(
            [
                "--image",
                "legacy-agent:test",
                "run",
                "--model",
                "provider/model",
                "--eval-image",
                "evaluator:test",
            ]
        )
        with contextlib.redirect_stderr(io.StringIO()):
            bench.resolve_image_args(parser, args)

        self.assertEqual(args.agent_image, "legacy-agent:test")
        self.assertEqual(args.eval_image, "evaluator:test")
        self.assertEqual(args.image, "legacy-agent:test")

    def test_subcommand_image_options_and_conflict(self) -> None:
        parser = bench.make_parser()
        args = parser.parse_args(
            [
                "run",
                "--agent-image",
                "agent:test",
                "--eval-image",
                "eval:test",
                "--model",
                "provider/model",
            ]
        )
        with contextlib.redirect_stderr(io.StringIO()):
            bench.resolve_image_args(parser, args)
        self.assertEqual(args.agent_image, "agent:test")
        self.assertEqual(args.eval_image, "eval:test")

        conflicting = parser.parse_args(
            [
                "--image",
                "legacy:test",
                "--agent-image",
                "agent:test",
                "run",
                "--model",
                "provider/model",
            ]
        )
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stderr(io.StringIO()):
                bench.resolve_image_args(parser, conflicting)

    def test_count_suite_families_from_private_checkout(self) -> None:
        manifest = bench.load_locker_manifest()
        with tempfile.TemporaryDirectory() as temp:
            tests_dir = Path(temp)
            (tests_dir / "manifest.json").write_text(
                json.dumps(manifest), encoding="utf-8"
            )
            families, cases = bench.count_suite_families(tests_dir)
            self.assertEqual(families, bench.EXPECTED)
            self.assertEqual(cases, {"P0": 8, "P1": 42, "P2": 23})

            (tests_dir / "manifest.json").write_text("not json", encoding="utf-8")
            families, cases = bench.count_suite_families(tests_dir)
            self.assertEqual(families, {tier: 0 for tier in bench.EXPECTED})
            self.assertIsNone(cases)

    def test_run_tests_uses_evaluator_image_without_host_test_mount(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workdir = root / "workdir"
            run_dir = root / "run"
            (workdir / "bin").mkdir(parents=True)
            (workdir / "bin" / "locker").write_text("ok", encoding="utf-8")
            run_dir.mkdir()

            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                result = bench.run_tests(
                    run_dir,
                    workdir,
                    engine="docker",
                    evaluator_image="evaluator:test",
                    dry_run=True,
                )

            self.assertTrue(result["test_ok"])
            command = stdout.getvalue()
            self.assertIn("evaluator:test", command)
            self.assertIn(f"{bench.EVALUATOR_TESTS_DIR}/run.py", command)
            self.assertNotIn(":/opt/opencode-bench/tests:ro", command)
            self.assertNotIn("locker-tests", command)


if __name__ == "__main__":
    unittest.main()
