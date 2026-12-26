"""Pure, deterministic evaluation. Use exact fractions until display time."""
import hashlib
import json
import re
from collections import defaultdict
from fractions import Fraction
from pathlib import Path


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)


def fingerprint(obj):
    text = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(text.encode()).hexdigest()


def _fields(obj, keys, where):
    if not isinstance(obj, dict):
        raise ValueError(f"{where}: expected an object")
    missing, extra = set(keys) - obj.keys(), obj.keys() - set(keys)
    if missing or extra:
        raise ValueError(f"{where}: missing {sorted(missing)}, unexpected {sorted(extra)}")


def _id(key):
    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", key):
        raise ValueError(f"invalid identifier: {key!r}")


def _text(value):
    if not isinstance(value, str) or not value.isprintable() or value.strip() != value or not 1 <= len(value) <= 120:
        raise ValueError("expected 1–120 printable characters, without outer whitespace")


def validate(policy):
    _fields(policy, ("schema", "revision", "minimum_pct", "tasks"), "policy")
    if type(policy["schema"]) is not int or policy["schema"] != 1:
        raise ValueError("unsupported schema")
    _id(policy["revision"])
    if type(policy["minimum_pct"]) is not int or not 0 <= policy["minimum_pct"] <= 100:
        raise ValueError("minimum_pct must be an integer from 0 to 100")
    if not isinstance(policy["tasks"], dict) or not policy["tasks"]:
        raise ValueError("empty task map")
    for task, spec in policy["tasks"].items():
        _id(task)
        _fields(spec, ("group", "checks"), task)
        _text(spec["group"])
        if not isinstance(spec["checks"], dict) or not spec["checks"]:
            raise ValueError(f"{task}: missing checks")
        for key, rule in spec["checks"].items():
            _id(key)
            _fields(rule, ("label", "axis", "points", "required"), f"{task}.{key}")
            _text(rule["label"])
            _text(rule["axis"])
            if type(rule["points"]) is not int or not 1 <= rule["points"] <= 1000:
                raise ValueError(f"{task}.{key}: expected positive integer points <= 1000")
            if type(rule["required"]) is not bool:
                raise ValueError(f"{task}.{key}: expected a boolean gate")


def _percent(fraction):
    return round(float(fraction * 100), 2)


def evaluate(policy, evidence):
    """Every check must exist. Explicit nulls are unreviewed, never false or free credit."""
    validate(policy)
    _fields(evidence, policy["tasks"], "task evidence")
    tasks, scores = [], []
    for tid, spec in sorted(policy["tasks"].items()):
        seen = evidence[tid]
        rules = spec["checks"]
        _fields(seen, rules, tid)
        axes = defaultdict(lambda: {"earned": 0, "possible": 0, "pending": 0})
        lost, gates, pending = [], [], []
        for key, rule in sorted(rules.items()):
            value = seen[key]
            points = rule["points"]
            axis = axes[rule["axis"]]
            axis["possible"] += points
            if value is True:
                axis["earned"] += points
            elif value is False:
                lost.append(key)
                if rule["required"]:
                    gates.append(key)
            elif value is None:
                pending.append(key)
                axis["pending"] += points
            else:
                raise ValueError(f"{tid}.{key}: use true, false or null")
        earned = sum(a["earned"] for a in axes.values())
        total = sum(a["possible"] for a in axes.values())
        fraction = Fraction(earned, total)
        if pending:
            status = "pending"
        else:
            scores.append(fraction)
            if gates:
                status = "blocked"
            elif fraction * 100 < policy["minimum_pct"]:
                status = "below_minimum"
            else:
                status = "pass"
        tasks.append(dict(id=tid, group=spec["group"], earned=earned, total=total,
                          score_pct=None if pending else _percent(fraction), status=status,
                          failed=lost, blockers=gates, pending=pending, axes=dict(axes)))
    return dict(policy=policy["revision"], policy_sha256=fingerprint(policy),
                evidence_sha256=fingerprint(evidence), count=len(tasks),
                passed=sum(r["status"] == "pass" for r in tasks),
                overall_pct=_percent(sum(scores) / len(tasks)) if len(scores) == len(tasks) else None,
                tasks=tasks)


def platform(result, version):
    _id(version)
    if result["overall_pct"] is None:
        raise ValueError("pending reviews cannot be exported as pass/fail")
    cases = []
    for row in result["tasks"]:
        missing = ", ".join(row["failed"]) or "无"
        gates = ", ".join(row["blockers"]) or "无"
        detail = (f"{row['earned']}/{row['total']} 分 · 未通过 {missing} · "
                  f"关键项失败 {gates} · {row['status']}")
        cases.append(dict(id=row["id"], group=row["group"], passed=row["status"] == "pass",
                          detail=detail))
    # A changed policy becomes a new suite, preventing accidental cross-revision imports.
    suite = "rubric-evaluation-engine-" + result["policy_sha256"][:16]
    return dict(schema_version=1, suite=suite, version=version, cases=cases)


def reweight(policy, changes):
    """The what-if experiment cannot change the task set, prompts or observed evidence."""
    from copy import deepcopy
    validate(policy)
    _fields(changes, ("revision", "minimum_pct", "overrides"), "alternative")
    if changes["revision"] == policy["revision"]:
        raise ValueError("a new policy needs a distinct revision")
    alt = deepcopy(policy)
    alt.update({k: changes[k] for k in ("revision", "minimum_pct")})
    if not isinstance(changes["overrides"], dict):
        raise ValueError("expected overrides by task")
    for tid, items in changes["overrides"].items():
        if tid not in alt["tasks"] or not isinstance(items, dict):
            raise ValueError(f"unknown or malformed task {tid}")
        rules = alt["tasks"][tid]["checks"]
        for cid, patch in items.items():
            if (cid not in rules or not isinstance(patch, dict) or not patch
                    or not patch.keys() <= {"points", "required"}):
                raise ValueError(f"invalid override {tid}.{cid}")
            rules[cid].update(patch)
    validate(alt)
    return alt
