"""Turn a pytest JUnit XML report into machine evidence for a PostgreSQL release gate.

Usage:
    python eval/scripts/pg_gate_evidence.py --junit report.xml --gate R-POSTGRES-MIGRATIONS \
        --out eval/results/phase7a/postgres/migrations_0011_0014.json

The output counts every test case in the report. ``unresolved`` is the number of cases that
failed, errored or were skipped. An empty report is unresolved too, so an empty run cannot pass a
gate. The JUnit XML itself is not copied: its failure text can contain connection details.
"""

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path


def summarize(junit: Path) -> dict[str, int]:
    cases = list(ET.parse(junit).getroot().iter("testcase"))
    counts = {"total": len(cases), "passed": 0, "failed": 0, "errored": 0, "skipped": 0}
    for case in cases:
        if case.find("failure") is not None:
            counts["failed"] += 1
        elif case.find("error") is not None:
            counts["errored"] += 1
        elif case.find("skipped") is not None:
            counts["skipped"] += 1
        else:
            counts["passed"] += 1
    unresolved = counts["failed"] + counts["errored"] + counts["skipped"]
    counts["unresolved"] = unresolved if counts["total"] else 1
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--junit", required=True, type=Path)
    parser.add_argument("--gate", required=True)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    evidence = {"gate": args.gate, "counts": summarize(args.junit)}
    evidence["unresolved"] = evidence["counts"]["unresolved"]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(evidence["counts"], ensure_ascii=False))


if __name__ == "__main__":
    main()
