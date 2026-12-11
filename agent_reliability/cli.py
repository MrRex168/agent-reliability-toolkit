from __future__ import annotations

import argparse
import importlib
import json
from pathlib import Path
from typing import Any

import yaml

from .core import evaluate_cases
from .history import EvaluationHistory
from .regression import compare_reports, validate_threshold
from .validation import case_fingerprints


def _load_symbol(spec: str) -> Any:
    module_name, symbol = spec.split(":", 1)
    return getattr(importlib.import_module(module_name), symbol)


class _UniqueKeyLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        keys = set()
        for key_node, _ in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                raise ValueError("YAML merge keys are unsupported; define assertion keys explicitly")
            key = self.construct_object(key_node, deep=deep)
            try:
                duplicate = key in keys
                keys.add(key)
            except TypeError as exc:
                raise ValueError("YAML mapping keys must be scalar") from exc
            if duplicate:
                raise ValueError(f"duplicate YAML key: {key!r}")
        return super().construct_mapping(node, deep=deep)


def _load_cases(path: Path, agent_override: str | None = None) -> tuple[Any, list[dict[str, Any]]]:
    data = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    if not isinstance(data, dict):
        raise ValueError("test file must be a YAML mapping")
    agent_spec = agent_override if agent_override is not None else data.get("agent")
    if not isinstance(agent_spec, str) or len(agent_spec.split(":")) != 2 or not all(agent_spec.split(":")):
        raise ValueError("agent must be specified as module:symbol")
    cases = data.get("cases")
    case_fingerprints(cases)
    try:
        agent = _load_symbol(agent_spec)
    except Exception as exc:
        raise ValueError(f"cannot load agent {agent_spec!r}: {exc}; check that its module is importable") from exc
    return agent, cases


def _print_report(report) -> None:
    print("\nAI Agent Reliability Report")
    print("───────────────────────────")
    print(f"Tests             {report.tests}")
    print(f"Runs per test     {report.runs_per_test}")
    print(f"Total runs        {report.total_runs}")
    print(f"Successful        {report.successful}")
    print(f"Failed            {report.failed}")
    print()
    print(f"Task success      {report.task_success:.1f}%")
    print(f"Consistency       {report.consistency:.1f}%")
    print(f"Avg latency       {report.average_latency_seconds:.3f}s")
    print(f"Reliability       {report.reliability_score:.1f}/100")
    print("\nPer-case success")
    successes = dict.fromkeys(report.case_fingerprints, 0)
    for run in report.runs:
        successes[run.test_id] += run.success
    for test_id, count in successes.items():
        print(f"  {test_id}: {count}/{report.runs_per_test} ({count / report.runs_per_test:.1%})")
    failures = [r for r in report.runs if not r.success]
    if failures:
        print("\nFailure Analysis")
        for result in failures:
            print(f"\n  {result.test_id} — run {result.run_number}")
            for failure in result.failure_categories:
                print(f"    [{failure.severity}] {failure.category.value}: {failure.message}")


def _print_regression(regression) -> None:
    status = "PASS" if regression.passed else "FAIL"
    print(f"\nRegression Check: {status}")
    print("───────────────────────────")
    for change in regression.changes:
        marker = "INFO" if change.metric == "consistency" else ("REGRESSION" if change.regressed else "OK")
        print(f"[{marker}] {change.metric}: {change.baseline:.1f} → {change.current:.1f} ({change.delta:+.1f})")
    print(f"Additional failures (per-case net) {regression.new_failures}")
    print(f"Fewer failures (per-case net)      {regression.resolved_failures}")
    print(f"Allowed drop       {regression.threshold:.1f}")


def _print_history(records) -> None:
    print("\nEvaluation History")
    print("──────────────────")
    if not records:
        print("No evaluations stored.")
        return
    for record in records:
        version = f" v{record.version}" if record.version else ""
        print(f"#{record.id}  {record.created_at}  {record.agent}{version}  reliability={record.reliability_score:.1f}  success={record.task_success:.1f}%  runs={record.total_runs}  failed={record.failed_runs}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate AI agent reliability through repeated tests.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    eval_parser = subparsers.add_parser("eval", help="Run an evaluation")
    eval_parser.add_argument("file", type=Path, help="YAML evaluation file")
    eval_parser.add_argument("--agent", help="Override the YAML agent with module:symbol")
    eval_parser.add_argument("--runs", type=int, default=10, help="Runs per test case (default: 10)")
    eval_parser.add_argument("--json", dest="json_path", type=Path, help="Write the full report as JSON")
    eval_parser.add_argument("--baseline", type=Path, help="Compare this evaluation against a previous JSON report")
    eval_parser.add_argument("--threshold", type=float, default=0.0, help="Allowed metric drop before regression (default: 0)")

    history_parser = subparsers.add_parser("history", help="Manage stored evaluation history")
    history_parser.add_argument("--db", type=Path, default=Path(".agent-reliability/history.db"), help="SQLite database path")
    history_subparsers = history_parser.add_subparsers(dest="history_command", required=True)
    save_parser = history_subparsers.add_parser("save", help="Save a JSON evaluation report")
    save_parser.add_argument("report", type=Path, help="Evaluation JSON report")
    save_parser.add_argument("--agent", default="unknown", help="Agent name")
    save_parser.add_argument("--version", help="Agent version")
    list_parser = history_subparsers.add_parser("list", help="List stored evaluations")
    list_parser.add_argument("--limit", type=int, default=20, help="Maximum records to show")
    show_parser = history_subparsers.add_parser("show", help="Show a stored evaluation")
    show_parser.add_argument("id", type=int, help="Evaluation ID")
    delete_parser = history_subparsers.add_parser("delete", help="Delete a stored evaluation")
    delete_parser.add_argument("id", type=int, help="Evaluation ID")
    compare_parser = history_subparsers.add_parser("compare", help="Compare two stored evaluations")
    compare_parser.add_argument("baseline_id", type=int, help="Baseline evaluation ID")
    compare_parser.add_argument("current_id", type=int, help="Current evaluation ID")
    compare_parser.add_argument("--threshold", type=float, default=0.0, help="Allowed metric drop")

    dashboard_parser = subparsers.add_parser("dashboard", help="Launch the local web dashboard")
    dashboard_parser.add_argument("--db", type=Path, default=Path(".agent-reliability/history.db"), help="SQLite database path")
    dashboard_parser.add_argument("--host", default="127.0.0.1", help="Bind host")
    dashboard_parser.add_argument("--port", type=int, default=5000, help="Bind port")

    args = parser.parse_args()

    try:
        _run(args)
    except (ValueError, TypeError, OSError, yaml.YAMLError, KeyError, RecursionError, RuntimeError) as exc:
        parser.error(str(exc))


def _run(args):
    if args.command == "eval":
        validate_threshold(args.threshold)
        baseline = json.loads(args.baseline.read_text(encoding="utf-8")) if args.baseline else None
        agent, cases = _load_cases(args.file, args.agent)
        report = evaluate_cases(agent, cases, runs_per_test=args.runs)
        _print_report(report)
        report_dict = report.to_dict()
        if args.json_path:
            try:
                payload = json.dumps(report_dict, indent=2, allow_nan=False)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"cannot export JSON; agent output must be JSON-compatible: {exc}") from exc
            args.json_path.write_text(payload, encoding="utf-8")
            print(f"\nJSON report written to {args.json_path}")
        if args.baseline:
            regression = compare_reports(baseline, report_dict, threshold=args.threshold)
            _print_regression(regression)
            if not regression.passed:
                raise SystemExit(1)
        return

    if args.command == "dashboard":
        from .dashboard import run_dashboard
        run_dashboard(args.db, host=args.host, port=args.port)
        return

    history = EvaluationHistory(args.db)
    if args.history_command == "save":
        report = json.loads(args.report.read_text(encoding="utf-8"))
        record_id = history.save(report, agent=args.agent, version=args.version)
        print(f"Saved evaluation #{record_id} to {args.db}")
    elif args.history_command == "list":
        _print_history(history.list(args.limit))
    elif args.history_command == "show":
        print(json.dumps(history.get(args.id), indent=2))
    elif args.history_command == "delete":
        history.delete(args.id)
        print(f"Deleted evaluation #{args.id}")
    elif args.history_command == "compare":
        regression = compare_reports(history.get(args.baseline_id), history.get(args.current_id), threshold=args.threshold)
        _print_regression(regression)
        if not regression.passed:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
