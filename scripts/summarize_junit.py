#!/usr/bin/env python3
"""Summarize JUnit XML reports for local use and GitHub Actions."""

from __future__ import annotations

import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


def _discover_reports(paths: list[str]) -> list[Path]:
    reports: list[Path] = []
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            found = sorted(path.rglob("*junit*.xml"))
            if not found:
                found = sorted(path.rglob("*.xml"))
            reports.extend(found)
        elif path.is_file():
            reports.append(path)
        else:
            print(f"WARNING: JUnit report path not found: {raw}")
    unique: list[Path] = []
    seen: set[Path] = set()
    for report in reports:
        resolved = report.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        unique.append(report)
    return unique


def _int_attr(element: ET.Element, name: str) -> int:
    try:
        return int(element.attrib.get(name, "0") or 0)
    except (TypeError, ValueError):
        return 0


def _float_attr(element: ET.Element, name: str) -> float:
    try:
        return float(element.attrib.get(name, "0") or 0)
    except (TypeError, ValueError):
        return 0.0


def summarize_report(path: Path) -> dict[str, Any]:
    tree = ET.parse(path)
    root = tree.getroot()
    testcases = list(root.iter("testcase"))
    failures = 0
    errors = 0
    skipped = 0
    duration = 0.0

    if testcases:
        for testcase in testcases:
            duration += _float_attr(testcase, "time")
            if testcase.find("failure") is not None:
                failures += 1
            elif testcase.find("error") is not None:
                errors += 1
            elif testcase.find("skipped") is not None:
                skipped += 1
        tests = len(testcases)
    else:
        suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
        tests = sum(_int_attr(suite, "tests") for suite in suites)
        failures = sum(_int_attr(suite, "failures") for suite in suites)
        errors = sum(_int_attr(suite, "errors") for suite in suites)
        skipped = sum(_int_attr(suite, "skipped") for suite in suites)
        duration = sum(_float_attr(suite, "time") for suite in suites)

    passed = max(0, tests - failures - errors - skipped)
    return {
        "name": path.name,
        "tests": tests,
        "passed": passed,
        "failures": failures,
        "errors": errors,
        "skipped": skipped,
        "duration_seconds": round(duration, 3),
    }


def _format_duration(seconds: float) -> str:
    if seconds >= 60:
        minutes = int(seconds // 60)
        remainder = seconds - minutes * 60
        return f"{minutes}m {remainder:.1f}s"
    return f"{seconds:.2f}s"


def _markdown(title: str, summaries: list[dict[str, Any]], warnings: list[str]) -> str:
    lines = [f"## {title}", ""]
    if warnings:
        for warning in warnings:
            lines.append(f"> Warning: {warning}")
        lines.append("")
    if not summaries:
        lines.append("No JUnit XML reports were found.")
        return "\n".join(lines) + "\n"

    lines.extend(
        [
            "| Report | Tests | Passed | Failures | Errors | Skipped | Duration |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for summary in summaries:
        lines.append(
            "| {name} | {tests} | {passed} | {failures} | {errors} | {skipped} | {duration} |".format(
                duration=_format_duration(summary["duration_seconds"]),
                **summary,
            )
        )
    totals = {
        key: sum(summary[key] for summary in summaries)
        for key in ("tests", "passed", "failures", "errors", "skipped")
    }
    total_duration = sum(summary["duration_seconds"] for summary in summaries)
    lines.append(
        "| **Total** | {tests} | {passed} | {failures} | {errors} | {skipped} | {duration} |".format(
            duration=_format_duration(total_duration),
            **totals,
        )
    )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", help="JUnit XML files or directories")
    parser.add_argument("--title", default="Test summary")
    parser.add_argument(
        "--write-summary",
        action="store_true",
        help="Append the Markdown summary to GITHUB_STEP_SUMMARY when set",
    )
    parser.add_argument("--json-output", type=Path, default=None)
    args = parser.parse_args(argv)

    reports = _discover_reports(args.reports)
    summaries: list[dict[str, Any]] = []
    warnings: list[str] = []
    for report in reports:
        try:
            summaries.append(summarize_report(report))
        except (ET.ParseError, OSError) as exc:
            warnings.append(f"{report}: {exc}")

    markdown = _markdown(args.title, summaries, warnings)
    sys.stdout.write(markdown)

    totals = {
        key: sum(summary[key] for summary in summaries)
        for key in (
            "tests",
            "passed",
            "failures",
            "errors",
            "skipped",
            "duration_seconds",
        )
    }
    print(
        "JUNIT_SUMMARY "
        + json.dumps(
            {
                "reports": len(summaries),
                **totals,
            },
            sort_keys=True,
        )
    )
    if args.json_output is not None:
        args.json_output.parent.mkdir(parents=True, exist_ok=True)
        args.json_output.write_text(
            json.dumps({"reports": summaries, "totals": totals}, indent=2) + "\n",
            encoding="utf-8",
        )
    if args.write_summary:
        location = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
        if location:
            with Path(location).open("a", encoding="utf-8") as handle:
                handle.write(markdown + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
