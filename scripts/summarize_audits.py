#!/usr/bin/env python3
"""Summarize dependency audit JSON reports for GitHub Actions."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def _pip_summary(path: Path) -> dict[str, Any]:
    payload = _load_json(path)
    if not isinstance(payload, dict):
        return {
            "gate": "pip-audit",
            "scope": "Python environment",
            "packages": 0,
            "vulnerabilities": 0,
            "details": [],
            "available": False,
        }
    dependencies = payload.get("dependencies")
    if not isinstance(dependencies, list):
        dependencies = []
    details: list[str] = []
    vulnerabilities = 0
    for dependency in dependencies:
        if not isinstance(dependency, dict):
            continue
        vulns = dependency.get("vulns") or []
        if not isinstance(vulns, list) or not vulns:
            continue
        vulnerabilities += len(vulns)
        ids = ", ".join(
            str(vuln.get("id") or "unknown")
            for vuln in vulns
            if isinstance(vuln, dict)
        )
        details.append(
            f"{dependency.get('name', 'unknown')} {dependency.get('version', '')}: {ids}"
        )
    return {
        "gate": "pip-audit",
        "scope": "Python environment",
        "packages": len(dependencies),
        "vulnerabilities": vulnerabilities,
        "details": details,
        "available": True,
    }


def _npm_summary(path: Path) -> dict[str, Any]:
    payload = _load_json(path)
    if not isinstance(payload, dict):
        return {
            "gate": "npm audit",
            "scope": "Node dependencies",
            "packages": 0,
            "vulnerabilities": 0,
            "details": [],
            "available": False,
        }
    metadata = payload.get("metadata") or {}
    counts = metadata.get("vulnerabilities") if isinstance(metadata, dict) else {}
    if not isinstance(counts, dict):
        counts = {}
    vulnerabilities = int(counts.get("total", 0) or 0)
    dependencies = metadata.get("dependencies") if isinstance(metadata, dict) else {}
    total_dependencies = 0
    if isinstance(dependencies, dict):
        total_dependencies = int(dependencies.get("total", 0) or 0)
    details: list[str] = []
    entries = payload.get("vulnerabilities")
    if isinstance(entries, dict):
        for name, entry in sorted(entries.items()):
            if not isinstance(entry, dict):
                continue
            severity = entry.get("severity", "unknown")
            via = entry.get("via") or []
            identifiers = []
            for item in via:
                if isinstance(item, dict):
                    identifiers.append(str(item.get("title") or item.get("url") or ""))
                elif item:
                    identifiers.append(str(item))
            detail = f"{name} ({severity})"
            if identifiers:
                detail += ": " + "; ".join(sorted(set(identifiers)))
            details.append(detail)
    return {
        "gate": "npm audit",
        "scope": "Node dependencies",
        "packages": total_dependencies,
        "vulnerabilities": vulnerabilities,
        "details": details,
        "available": True,
    }


def _format_duration(seconds: float | None) -> str:
    if seconds is None:
        return "n/a"
    if seconds >= 60:
        minutes = int(seconds // 60)
        return f"{minutes}m {seconds - minutes * 60:.1f}s"
    return f"{seconds:.2f}s"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pip-json", type=Path, default=None)
    parser.add_argument("--npm-json", type=Path, default=None)
    parser.add_argument("--duration-seconds", type=float, default=None)
    parser.add_argument("--title", default="Dependency security audits")
    parser.add_argument("--write-summary", action="store_true")
    args = parser.parse_args(argv)

    summaries: list[dict[str, Any]] = []
    if args.pip_json is not None:
        summaries.append(_pip_summary(args.pip_json))
    if args.npm_json is not None:
        summaries.append(_npm_summary(args.npm_json))

    lines = [
        f"## {args.title}",
        "",
        "| Audit | Scope | Packages checked | Vulnerabilities | Result |",
        "| --- | --- | ---: | ---: | --- |",
    ]
    for summary in summaries:
        if not summary["available"]:
            result = "report unavailable"
        else:
            result = "clean" if summary["vulnerabilities"] == 0 else "needs attention"
        lines.append(
            "| {gate} | {scope} | {packages} | {vulnerabilities} | {result} |".format(
                result=result,
                **summary,
            )
        )
    lines.append("")
    lines.append(f"Elapsed: {_format_duration(args.duration_seconds)}")
    details = [
        f"{summary['gate']}: {detail}"
        for summary in summaries
        for detail in summary["details"]
    ]
    if details:
        lines.extend(["", "### Vulnerability details", ""])
        lines.extend(f"- {detail}" for detail in details)
    markdown = "\n".join(lines) + "\n"
    sys.stdout.write(markdown)

    total_vulnerabilities = sum(summary["vulnerabilities"] for summary in summaries)
    print(
        "AUDIT_SUMMARY "
        + json.dumps(
            {
                "audits": len(summaries),
                "vulnerabilities": total_vulnerabilities,
            },
            sort_keys=True,
        )
    )
    if args.write_summary:
        location = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
        if location:
            with Path(location).open("a", encoding="utf-8") as handle:
                handle.write(markdown + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
