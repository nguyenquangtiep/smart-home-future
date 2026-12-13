"""Run the evaluation suites and print passed/total for each.

Suites:
- agent regression (``agent_regression.jsonl``): the sample LangGraph agent.
- planning control (``planning_vi.jsonl``): deterministic control around the planner, with
  scripted model output. No live LLM is called, and this suite does not measure model quality.

Exit code is 0 only when every case of every suite passes.

Usage: python eval/scripts/run_eval.py [--dataset PATH] [--planning-dataset PATH]
                                       [--json-out PATH]
"""

import argparse
import json
import sys
from pathlib import Path

from output_guard import write_evidence
from smarthome.agent.graph import build_graph
from smarthome.evaluation import (
    DEFAULT_DATASET,
    PLANNING_DATASET,
    SUPERSEDED_BY_FINAL_GATE,
    load_cases,
    load_planning_cases,
    run_case,
    run_planning_suite,
    summarize_planning,
)


def _run_regression(dataset: Path) -> bool:
    cases = load_cases(dataset)
    graph = build_graph()
    results = [run_case(case, graph) for case in cases]

    for r in results:
        status = "PASS" if r.passed else "FAIL"
        print(f"[{status}] {r.case.id}: intent={r.intent}")
        if not r.passed:
            print(
                f"       expected intent={r.case.expected_intent}, "
                f"reply containing {r.case.expected_reply_contains!r}; got {r.reply!r}"
            )

    passed = sum(r.passed for r in results)
    print(f"\n{passed}/{len(results)} agent regression cases passed\n")
    return bool(results) and passed == len(results)


def _run_planning(dataset: Path, json_out: Path | None, allow_overwrite: bool = False) -> bool:
    results = run_planning_suite(load_planning_cases(dataset))

    superseded_ok = 0
    for r in results:
        current = SUPERSEDED_BY_FINAL_GATE.get(r.case.id)
        if current is not None and not r.passed:
            # Historical expectation replaced by the V6 final gate: verify the current one instead.
            matches = r.status == current["status"] and tuple(r.steps) == tuple(current["steps"])
            superseded_ok += int(matches)
            status = "SUPERSEDED-OK" if matches else "FAIL"
            print(
                f"[{status}] {r.case.id}: status={r.status} steps={list(r.steps)} (current policy)"
            )
            continue
        status = "PASS" if r.passed else "FAIL"
        print(f"[{status}] {r.case.id}: status={r.status} steps={list(r.steps)}")
        if not r.passed:
            print(
                f"       expected status={r.case.expected_status} "
                f"steps={list(r.case.expected_steps)}"
            )

    summary = summarize_planning(results, dataset)
    if json_out is not None:
        write_evidence(
            json_out,
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
            allow_overwrite=allow_overwrite,
        )
        print(f"wrote {json_out}")
    passed = summary["measured"]["passed"]
    total = summary["measured"]["total"]
    print(f"\n{passed}/{total} planning control cases passed (historical expectations)")
    current_ok = passed + superseded_ok
    print(
        f"{current_ok}/{total} under the current V6 policy "
        f"({superseded_ok} superseded case(s) verified against their current expectation)"
    )
    return bool(results) and current_ok == total


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--planning-dataset", type=Path, default=PLANNING_DATASET)
    parser.add_argument("--json-out", type=Path, default=None)
    parser.add_argument("--allow-overwrite", action="store_true")
    args = parser.parse_args(argv)

    regression_ok = _run_regression(args.dataset)
    planning_ok = _run_planning(args.planning_dataset, args.json_out, args.allow_overwrite)
    return 0 if regression_ok and planning_ok else 1


if __name__ == "__main__":
    sys.exit(main())
