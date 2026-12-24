#!/usr/bin/env python3
"""Run CKL and Naked Bible research integrity checks with JUnit output."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Check:
    name: str
    command: tuple[str, ...]
    stdout_name: str
    timeout_seconds: int
    skip_reason: str = ""


def build_checks(db_path: Path) -> list[Check]:
    return [
        Check(
            "ckl-json-validation",
            (
                sys.executable,
                "tools/ckl_validate.py",
                "--root",
                "framework/canonical_library",
                "--json",
            ),
            "ckl-validation.json",
            300,
        ),
        Check(
            "ckl-sqlite-build",
            (
                sys.executable,
                "-m",
                "framework.canonical_library",
                "prepare-db",
                "--output",
                str(db_path),
            ),
            "ckl-prepare-db.log",
            900,
        ),
        Check(
            "ckl-sqlite-verify",
            (
                sys.executable,
                "-m",
                "framework.canonical_library",
                "verify-db",
                "--database",
                str(db_path),
            ),
            "ckl-verify-db.log",
            900,
        ),
        Check(
            "naked-bible-archive-validate",
            (sys.executable, "tools/naked_bible_research.py", "validate"),
            "naked-bible-validate.json",
            300,
        ),
        Check(
            "naked-bible-archive-report",
            (sys.executable, "tools/naked_bible_research.py", "report"),
            "naked-bible-report.json",
            300,
        ),
        Check(
            "naked-bible-beta-artifact-validate",
            (sys.executable, "scripts/validate_naked_bible_artifacts.py"),
            "naked-bible-beta-artifact-validation.json",
            120,
        ),
        Check(
            "naked-bible-beta-verify",
            (sys.executable, "tools/naked_bible_public_beta.py", "verify"),
            "naked-bible-beta-verify.json",
            300,
            _deterministic_verify_skip_reason(),
        ),
    ]


def _deterministic_verify_skip_reason() -> str:
    transcript_dir = ROOT / "plaisio-source-cache" / "text"
    if transcript_dir.is_dir():
        return ""
    return (
        "Deterministic transcript-derived rebuild requires local "
        "plaisio-source-cache/text, which is not committed; committed beta "
        "artifacts were validated by naked-bible-beta-artifact-validate."
    )


def _tail(path: Path, *, empty: str = "") -> str:
    if not path.is_file():
        return empty
    text = path.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        return empty
    return text[-4000:]


def run_checks(checks: list[Check], artifacts: Path) -> list[dict[str, object]]:
    artifacts.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, object]] = []
    environment = os.environ.copy()
    environment.setdefault("PYTHONUNBUFFERED", "1")

    for check in checks:
        stdout_path = artifacts / check.stdout_name
        stderr_path = artifacts / f"{check.name}.stderr.log"
        if check.skip_reason:
            results.append(
                {
                    "name": check.name,
                    "command": " ".join(check.command),
                    "duration_seconds": 0.0,
                    "returncode": 0,
                    "failure": "",
                    "skipped": True,
                    "skip_reason": check.skip_reason,
                    "stdout": "",
                    "stderr": "",
                }
            )
            print(
                f"RESEARCH_INTEGRITY {check.name} skipped 0.00s "
                f"({check.skip_reason})",
                flush=True,
            )
            continue
        started = time.perf_counter()
        failure = ""
        returncode = -1
        try:
            with stdout_path.open("wb") as stdout_handle, stderr_path.open("wb") as stderr_handle:
                completed = subprocess.run(
                    check.command,
                    cwd=ROOT,
                    env=environment,
                    stdout=stdout_handle,
                    stderr=stderr_handle,
                    timeout=check.timeout_seconds,
                    check=False,
                )
            returncode = completed.returncode
            if returncode != 0:
                stderr_tail = _tail(stderr_path)
                stdout_tail = _tail(stdout_path)
                failure = (
                    f"exit code {returncode}"
                    + (f"\nstderr:\n{stderr_tail}" if stderr_tail else "")
                    + (f"\nstdout:\n{stdout_tail}" if stdout_tail else "")
                )
        except subprocess.TimeoutExpired:
            failure = f"timed out after {check.timeout_seconds} seconds"
        except OSError as exc:
            failure = f"could not run command: {exc}"
        duration = time.perf_counter() - started
        results.append(
            {
                "name": check.name,
                "command": " ".join(check.command),
                "duration_seconds": round(duration, 3),
                "returncode": returncode,
                "failure": failure,
                "skipped": False,
                "stdout": stdout_path.name,
                "stderr": stderr_path.name,
            }
        )
        print(
            f"RESEARCH_INTEGRITY {check.name} "
            f"{'passed' if not failure else 'failed'} {duration:.2f}s",
            flush=True,
        )
        if failure:
            print(failure, flush=True)
    return results


def write_junit(results: list[dict[str, object]], path: Path) -> None:
    failures = sum(1 for result in results if result["failure"])
    skipped = sum(1 for result in results if result.get("skipped"))
    total_duration = sum(float(result["duration_seconds"]) for result in results)
    testsuites = ET.Element("testsuites")
    suite = ET.SubElement(
        testsuites,
        "testsuite",
        {
            "name": "research-integrity",
            "tests": str(len(results)),
            "failures": str(failures),
            "errors": "0",
            "skipped": str(skipped),
            "time": f"{total_duration:.6f}",
        },
    )
    for result in results:
        testcase = ET.SubElement(
            suite,
            "testcase",
            {
                "classname": "research-integrity",
                "name": str(result["name"]),
                "time": f"{float(result['duration_seconds']):.6f}",
            },
        )
        if result.get("skipped"):
            ET.SubElement(
                testcase,
                "skipped",
                {"message": str(result.get("skip_reason") or "skipped")},
            )
            continue
        failure = str(result["failure"])
        if failure:
            node = ET.SubElement(
                testcase,
                "failure",
                {"message": failure.splitlines()[0][:500]},
            )
            node.text = failure
    path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(testsuites).write(path, encoding="utf-8", xml_declaration=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, default=Path("artifacts/research"))
    parser.add_argument(
        "--database",
        type=Path,
        default=ROOT / ".bhf" / "ckl.sqlite",
        help="CKL SQLite database path used for prepare/verify checks",
    )
    parser.add_argument("--junitxml", type=Path, default=None)
    args = parser.parse_args(argv)

    artifacts = args.artifacts
    artifacts.mkdir(parents=True, exist_ok=True)
    junit_path = args.junitxml or artifacts / "junit.xml"
    args.database.parent.mkdir(parents=True, exist_ok=True)
    results = run_checks(build_checks(args.database), artifacts)
    write_junit(results, junit_path)
    failures = sum(1 for result in results if result["failure"])
    skipped = sum(1 for result in results if result.get("skipped"))
    print(
        f"RESEARCH_INTEGRITY_SUMMARY tests={len(results)} "
        f"failures={failures} skipped={skipped} junit={junit_path}",
        flush=True,
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
