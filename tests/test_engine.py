import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO

from rubric_engine.__main__ import DATA, compare, main
from rubric_engine.scoring import evaluate, fingerprint, load, platform, reweight, validate


class ScoringTests(unittest.TestCase):
    def setUp(self):
        self.policy = load(DATA / "policy.json")
        self.observed = load(DATA / "checks.json")
        self.alternate = load(DATA / "equal.json")
        self.candidate = self.observed["candidate"]

    def run_index(self):
        result = evaluate(self.policy, self.candidate)
        return next(r for r in result["tasks"] if r["id"] == "label_index")

    def test_above_line_is_still_blocked(self):
        row = self.run_index()
        self.assertEqual((row["score_pct"], row["status"], row["blockers"]), (90, "blocked", ["rebuild"]))

    def test_altering_only_gate_does_not_change_points(self):
        before = self.run_index()
        self.policy["tasks"]["label_index"]["checks"]["rebuild"]["required"] = False
        after = self.run_index()
        self.assertEqual((after["score_pct"], after["status"]), (before["score_pct"], "pass"))

    def test_clearing_failure_restores_full_score(self):
        self.candidate["label_index"]["rebuild"] = True
        result = evaluate(self.policy, self.candidate)
        self.assertEqual((result["overall_pct"], result["passed"]), (100, 6))

    def test_equal_threshold_is_inclusive(self):
        self.policy = reweight(self.policy, self.alternate)
        self.assertEqual(self.run_index()["status"], "pass")
        self.policy["minimum_pct"] = 81
        self.assertEqual(self.run_index()["status"], "below_minimum")

    def test_threshold_never_uses_display_rounding(self):
        # 1543 / 2303 displays as 67.00% but is strictly below 67%.
        checks = self.policy["tasks"]["label_index"]["checks"]
        for rule in checks.values():
            rule.update(points=500, required=False)
        checks["legacy"]["points"] = 43
        checks["rebuild"]["points"] = 760
        self.policy["minimum_pct"] = 67
        self.assertEqual(self.run_index()["score_pct"], 67.0)
        self.assertEqual(self.run_index()["status"], "below_minimum")

    def test_each_task_has_one_vote_in_macro_average(self):
        self.policy["tasks"]["loan_gaps"]["checks"]["empty"]["points"] = 1000
        self.assertEqual(evaluate(self.policy, self.candidate)["overall_pct"], 98.33)

    def test_null_cannot_be_published(self):
        self.candidate["label_index"]["legacy"] = None
        result = evaluate(self.policy, self.candidate)
        self.assertIsNone(result["overall_pct"])
        self.assertEqual(self.run_index()["status"], "pending")
        with self.assertRaises(ValueError):
            platform(result, "demo")

    def test_integer_is_not_boolean_evidence(self):
        for value in (0, 1, "yes", [], {}):
            self.candidate["label_index"]["legacy"] = value
            with self.assertRaises(ValueError):
                evaluate(self.policy, self.candidate)

    def test_missing_and_extra(self):
        for batch in (self.candidate, self.candidate["label_index"]):
            old = batch.copy()
            batch["surprise"] = True
            with self.assertRaisesRegex(ValueError, "unexpected"):
                evaluate(self.policy, self.candidate)
            batch.pop("surprise")
            batch.pop(next(iter(batch)))
            with self.assertRaisesRegex(ValueError, "missing"):
                evaluate(self.policy, self.candidate)
            batch.update(old)

    def test_invalid_points(self):
        for v in [True, 1.1, -1, 0, 1001, None]:
            self.policy["tasks"]["loan_gaps"]["checks"]["empty"]["points"] = v
            with self.assertRaises(ValueError):
                validate(self.policy)

    def test_required_is_boolean(self):
        self.policy["tasks"]["loan_gaps"]["checks"]["empty"]["required"] = 1
        with self.assertRaises(ValueError):
            validate(self.policy)

    def test_bad_policy(self):
        for patch in ({"schema": True}, {"tasks": {}}, {"minimum_pct": 120},
                      {"revision": "../release"}, {"other": 1}):
            with self.assertRaises(ValueError):
                validate({**self.policy, **patch})

    def test_weights_cannot_redefine_checks(self):
        self.alternate["overrides"]["loan_gaps"]["empty"]["label"] = "weaker"
        with self.assertRaises(ValueError):
            reweight(self.policy, self.alternate)

    def test_isolated_experiment(self):
        old = deepcopy(self.policy)
        alt = reweight(self.policy, self.alternate)
        result = compare(self.policy, self.observed, alt)
        self.assertEqual(self.policy, old)
        self.assertEqual(result["check_changes"]["regressed"], ["label_index.rebuild"])
        self.assertEqual(len(result["check_changes"]["improved"]), 6)
        self.assertEqual(result["changed_verdicts"]["candidate"],
                         [{"id": "label_index", "before": "blocked", "after": "pass"}])

    def test_hash_stability(self):
        self.assertEqual(fingerprint(dict(a=1, b=2)), fingerprint(dict(b=2, a=1)))
        alt = reweight(self.policy, self.alternate)
        a, b = (evaluate(p, self.candidate) for p in (self.policy, alt))
        self.assertEqual(a["evidence_sha256"], b["evidence_sha256"])
        self.assertNotEqual(platform(a, "test")["suite"], platform(b, "test")["suite"])

    def test_duplicate_keys(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "x.json"
            p.write_text('{"task": {"x": 1, "x": 2}}')
            with self.assertRaisesRegex(ValueError, "duplicate"):
                load(p)

    def test_cli_and_gate(self):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(main(["validate"]), 0)
            self.assertEqual(main(["score", "--gate"]), 1)
            self.assertEqual(main(["score", "--version", "missing"]), 2)

    def test_snapshot(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            self.assertEqual(main(["compare", "--out", tmp]), 0)
            for file in (DATA.parent / "reports").iterdir():
                self.assertEqual(file.read_bytes(), (Path(tmp) / file.name).read_bytes())
