"""CLI for validating policies and comparing submissions under locked evidence."""
import argparse
import json
import sys
from pathlib import Path

from .scoring import evaluate, load, platform, reweight, validate

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples"


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8", newline="\n")


def compare(policy, scores, alternative):
    versions = ("baseline", "candidate")
    if not isinstance(scores, dict) or set(scores) != set(versions):
        raise ValueError("expected baseline and candidate")
    matrix = {p["revision"]: {v: evaluate(p, scores[v]) for v in versions}
              for p in (policy, alternative)}
    original, changed = matrix.values()
    diffs = {}
    for v in versions:
        diffs[v] = [
            {"id": a["id"], "before": a["status"], "after": b["status"]}
            for a, b in zip(original[v]["tasks"], changed[v]["tasks"], strict=True)
            if a["status"] != b["status"]
        ]
    flips = {"improved": [], "regressed": []}
    for task, checks in sorted(scores["baseline"].items()):
        for item, left in sorted(checks.items()):
            right = scores["candidate"][task][item]
            if left is None or right is None:
                raise ValueError("complete both submissions before comparing")
            if left != right:
                category = "improved" if right else "regressed"
                flips[category].append(f"{task}.{item}")
    return dict(matrix=matrix, changed_verdicts=diffs, check_changes=flips)


def markdown(analysis):
    lines = ["# 同一份程序，换一套验收标准", "",
             "两版程序各运行一次采集检查结果，两套评分标准复用相同布尔证据。"
             "表里的平均分对题目等权，放行还要求所有关键检查通过。", "",
             "| 评分标准 | 程序 | 平均分（百分制） | 通过 | 关键项拦截 |",
             "| --- | --- | ---: | ---: | ---: |"]
    for rev, versions in analysis["matrix"].items():
        for ver, run in versions.items():
            stops = sum(t["status"] == "blocked" for t in run["tasks"])
            lines.append(f"| {rev} | {ver} | {run['overall_pct']:.2f} | "
                         f"{run['passed']}/{run['count']} | {stops} |")
    changes = analysis["check_changes"]
    lines += ["", "## 代码修改影响", "",
              f"改善 {len(changes['improved'])} 项，退步 {len(changes['regressed'])} 项。"
              "两版都未整题通过时，也可能有以前能通过的子项退步。", "",
              "改善项为 " + ("、".join(changes['improved']) or "无") + "。",
              "", "退步项为 " + ("、".join(changes['regressed']) or "无") + "。",
              "", "## 逐题核对", "",
              "下表每行固定同一份程序。右侧只改变评分标准。", "",
              "| 程序 | 题目 | 原始得分 | 原判定 | 新得分 | 新判定 | 未通过的检查 |",
              "| --- | --- | ---: | --- | ---: | --- | --- |"]
    a, b = analysis["matrix"].values()
    for ver in a:
        for x, y in zip(a[ver]["tasks"], b[ver]["tasks"], strict=True):
            failed = "、".join(x["failed"]) or "无"
            lines.append(f"| {ver} | {x['id']} | {x['earned']}/{x['total']} | {x['status']} "
                         f"| {y['earned']}/{y['total']} | {y['status']} | {failed} |")
    lines += ["", "`blocked` 表示关键项失败，`below_minimum` 表示未达到分数线。"
              "两个条件同时不满足时，表内优先显示关键项失败。"
              "[分值](../examples/policy.json)与[等权方案](../examples/equal.json)可逐项核对。失败项及输入指纹见 [原始分析](analysis.json)。"]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for action in ("validate", "score", "compare"):
        p = sub.add_parser(action)
        p.add_argument("--policy", type=Path, default=DATA / "policy.json")
        if action == "validate":
            continue
        p.add_argument("--evidence", type=Path, default=DATA / "checks.json")
        if action == "compare":
            p.add_argument("--alternative", type=Path, default=DATA / "equal.json")
            p.add_argument("--out", type=Path, default=Path("out"))
        else:
            p.add_argument("--version", default="candidate")
            p.add_argument("--gate", action="store_true", help="exit 1 if any task fails")
    args = parser.parse_args(argv)
    try:
        policy = load(args.policy)
        validate(policy)
        if args.cmd == "validate":
            print(f"OK {policy['revision']} {len(policy['tasks'])} tasks")
            return 0
        data = load(args.evidence)
        if args.cmd == "score":
            if not isinstance(data, dict) or args.version not in data:
                raise ValueError("unknown version")
            result = evaluate(policy, data[args.version])
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return int(args.gate and result["passed"] != result["count"])
        alternative = reweight(policy, load(args.alternative))
        result = compare(policy, data, alternative)
        # Validate both outputs before writing anything.
        exports = {v: platform(run, v) for v, run in result["matrix"][policy["revision"]].items()}
        targets = {args.out / f"{v}.json" for v in exports} | {args.out/"analysis.json", args.out/"report.md"}
        if {p.resolve() for p in targets} & {p.resolve() for p in (args.policy, args.alternative, args.evidence)}:
            raise ValueError("output would overwrite an input")
        args.out.mkdir(parents=True, exist_ok=True)
        for version, export in exports.items():
            dump(args.out / f"{version}.json", export)
        dump(args.out / "analysis.json", result)
        report = markdown(result)
        (args.out / "report.md").write_text(report, encoding="utf-8", newline="\n")
        print(report.split("##")[0])
        return 0
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
