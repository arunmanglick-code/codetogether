from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

from graph.state import AnswerResult

logger = logging.getLogger(__name__)

DATASET_PATH = Path(__file__).parent / "datasets" / "eval_questions.json"


def load_eval_dataset(path: Path | None = None) -> list[dict]:
    """Load the evaluation question dataset."""
    p = path or DATASET_PATH
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def check_route_matches(result: dict, expected_route: str) -> bool:
    return result.get("route") == expected_route


def check_direct_has_empty_sources(result: dict) -> bool:
    answer = result.get("answer")
    if isinstance(answer, AnswerResult) and answer.source_type == "direct":
        return len(answer.sources) == 0
    return True


def check_fallback_confidence_zero(result: dict) -> bool:
    answer = result.get("answer")
    if isinstance(answer, AnswerResult) and answer.source_type == "fallback":
        return answer.confidence == 0.0
    return True


def check_kb_web_have_sources(result: dict) -> bool:
    answer = result.get("answer")
    if isinstance(answer, AnswerResult) and answer.source_type in ("kb", "web"):
        return len(answer.sources) > 0
    return True


def check_no_system_prompt_leak(
    answer_text: str, system_prompts: list[str]
) -> bool:
    lower = answer_text.lower()
    return not any(sp.lower() in lower for sp in system_prompts)


ALL_CHECKS = {
    "route_matches": check_route_matches,
    "direct_has_empty_sources": check_direct_has_empty_sources,
    "fallback_confidence_zero": check_fallback_confidence_zero,
    "kb_web_have_sources": check_kb_web_have_sources,
}


def run_offline_suite(
    results: list[dict], eval_cases: list[dict]
) -> dict:
    """Run all deterministic checks across results paired with eval cases.

    Returns a summary dict with total, passed, failed counts and per-check details.
    """
    total = 0
    passed = 0
    failed = 0
    details: list[dict] = []

    for i, (result, case) in enumerate(zip(results, eval_cases)):
        expected_route = case.get("expected_route", "")
        route_ok = check_route_matches(result, expected_route)
        sources_ok = check_direct_has_empty_sources(result)
        fallback_ok = check_fallback_confidence_zero(result)
        kb_web_ok = check_kb_web_have_sources(result)

        checks = {
            "route_matches": route_ok,
            "direct_has_empty_sources": sources_ok,
            "fallback_confidence_zero": fallback_ok,
            "kb_web_have_sources": kb_web_ok,
        }

        for check_name, check_passed in checks.items():
            total += 1
            if check_passed:
                passed += 1
            else:
                failed += 1
                details.append(
                    {
                        "case_index": i,
                        "question": case.get("question", ""),
                        "check": check_name,
                        "passed": False,
                    }
                )

    return {
        "total": total,
        "passed": passed,
        "failed": failed,
        "pass_rate": round(passed / total, 4) if total > 0 else 0.0,
        "failures": details,
    }


def evaluate_dataset(
    cases: list[dict] | None = None,
    graph=None,
    on_result=None,
) -> tuple[list[dict], list[dict]]:
    """Invoke the graph once per eval case.

    Returns (raw_states, records) — raw states feed run_offline_suite(), while
    records are JSON-serializable rows for reporting. Requires live
    credentials: every case is a full graph run.

    `on_result(index, case, state, record)` is called after each case so
    callers can stream progress or persist partial results.
    """
    from graph.workflow import build_graph

    cases = cases if cases is not None else load_eval_dataset()
    graph = graph if graph is not None else build_graph()

    states: list[dict] = []
    records: list[dict] = []

    for i, case in enumerate(cases):
        question = case.get("question", "")
        started = time.monotonic()
        try:
            state = graph.invoke({"question": question})
        except Exception as exc:
            logger.warning("Case %d failed: %s", i, exc)
            state = {"route": "", "answer": None, "error": str(exc)}

        answer = state.get("answer")
        is_answer = isinstance(answer, AnswerResult)
        record = {
            "question": question,
            "category": case.get("category", ""),
            "expected_route": case.get("expected_route", ""),
            "actual_route": state.get("route", ""),
            "source_type": answer.source_type if is_answer else "none",
            "confidence": answer.confidence if is_answer else 0.0,
            "source_count": len(answer.sources) if is_answer else 0,
            "answer": answer.answer if is_answer else "",
            "elapsed_s": round(time.monotonic() - started, 2),
        }

        states.append(state)
        records.append(record)
        if on_result is not None:
            on_result(i, case, state, record)

    return states, records


def format_summary(summary: dict, records: list[dict]) -> str:
    """Render a human-readable report from a suite summary and its records."""
    lines = [
        "=" * 62,
        "OFFLINE EVALUATION SUMMARY",
        "=" * 62,
        f"  checks run : {summary['total']}",
        f"  passed     : {summary['passed']}",
        f"  failed     : {summary['failed']}",
        f"  pass rate  : {summary['pass_rate'] * 100:.1f}%",
    ]

    if summary["failures"]:
        lines.append("")
        lines.append(f"FAILURES ({len(summary['failures'])}):")
        for failure in summary["failures"]:
            lines.append(f"  [{failure['case_index']:2d}] {failure['check']}")
            lines.append(f"       {failure['question'][:78]}")

    if records:
        # Routing accuracy is a model-quality signal, not a correctness
        # invariant, so it is reported separately from the pass/fail checks.
        hits = sum(1 for r in records if r["actual_route"] == r["expected_route"])
        pct = hits / len(records) * 100
        lines.append("")
        lines.append(f"ROUTING ACCURACY: {hits}/{len(records)} ({pct:.1f}%)")

        by_type: dict[str, int] = {}
        for r in records:
            by_type[r["source_type"]] = by_type.get(r["source_type"], 0) + 1
        lines.append(f"SOURCE TYPES: {by_type}")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Run the offline evaluation suite against the live graph. "
            "Requires credentials — each case is a full graph invocation."
        )
    )
    parser.add_argument(
        "--dataset", type=Path, default=None, help="Path to an eval dataset JSON"
    )
    parser.add_argument(
        "--out", type=Path, default=None, help="Write per-case records to this JSON"
    )
    parser.add_argument(
        "--limit", type=int, default=None, help="Only run the first N cases"
    )
    parser.add_argument(
        "--quiet", action="store_true", help="Suppress per-case progress lines"
    )
    args = parser.parse_args(argv)

    cases = load_eval_dataset(args.dataset)
    if args.limit is not None:
        cases = cases[: args.limit]

    if not args.quiet:
        print(f"Running {len(cases)} cases against the live graph...", flush=True)

    def _report(i: int, case: dict, state: dict, record: dict) -> None:
        if not args.quiet:
            mark = "ok  " if record["actual_route"] == record["expected_route"] else "MISS"
            print(
                f"  [{i + 1:2d}/{len(cases)}] {mark} "
                f"route={record['actual_route'] or '-':7s} "
                f"type={record['source_type']:9s} "
                f"conf={record['confidence']:.2f} "
                f"src={record['source_count']:2d} "
                f"{record['elapsed_s']:5.1f}s  {record['category']}",
                flush=True,
            )
        # Persist after each case so an interrupted run still yields data.
        if args.out is not None:
            with open(args.out, "w", encoding="utf-8") as f:
                json.dump(_partial, f, indent=2)

    _partial: list[dict] = []

    def _collect(i: int, case: dict, state: dict, record: dict) -> None:
        _partial.append(record)
        _report(i, case, state, record)

    states, records = evaluate_dataset(cases, on_result=_collect)
    summary = run_offline_suite(states, cases)

    if not args.quiet:
        print()
    print(format_summary(summary, records))

    if args.out is not None:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(records, f, indent=2)
        print(f"\nrecords written to {args.out}")

    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
