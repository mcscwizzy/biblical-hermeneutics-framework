#!/usr/bin/env python3
"""Validate committed Naked Bible beta artifacts without the local transcript cache."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import naked_bible_public_beta as beta_tool


PUBLIC_BETA = ROOT / "bhf_web/data/naked_bible_public_beta.json"
PUBLIC_AUDIT = (
    ROOT
    / "docs/narrative-explorer/naked-bible-transcript-audit/public-beta/public-beta-audit.json"
)
COMMUNITY_BETA = ROOT / "bhf_web/data/naked_bible_community_beta.json"
COMMUNITY_AUDIT = (
    ROOT
    / "docs/narrative-explorer/naked-bible-transcript-audit/community-beta/community-beta-audit.json"
)
COVERAGE_REPORT = (
    ROOT
    / "docs/narrative-explorer/naked-bible-transcript-audit/community-beta/community-beta-coverage-report.md"
)


def _load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    errors: list[str] = []
    for path in (PUBLIC_BETA, PUBLIC_AUDIT, COMMUNITY_BETA, COMMUNITY_AUDIT, COVERAGE_REPORT):
        if not path.is_file():
            errors.append(f"required artifact is missing: {path.relative_to(ROOT)}")
    if errors:
        print(json.dumps({"valid": False, "errors": errors}, indent=2))
        print("\n".join(errors), file=sys.stderr)
        return 1

    public_beta = _load_json(PUBLIC_BETA)
    public_audit = _load_json(PUBLIC_AUDIT)
    community_beta = _load_json(COMMUNITY_BETA)
    community_audit = _load_json(COMMUNITY_AUDIT)
    coverage_report = COVERAGE_REPORT.read_text(encoding="utf-8")

    errors.extend(beta_tool.validate_public_beta(public_beta, public_audit))
    if community_beta != public_beta:
        errors.append("community beta file does not match the public beta projection")
    if community_audit != public_audit:
        errors.append("community audit manifest does not match the public audit manifest")
    expected_report = beta_tool.render_coverage_report(public_beta, public_audit)
    if coverage_report != expected_report:
        errors.append("committed coverage report does not match the committed beta artifacts")

    result = {
        "valid": not errors,
        "checks": [
            "validate_public_beta",
            "community_beta_matches_public_beta",
            "community_audit_matches_public_audit",
            "coverage_report_matches_artifacts",
        ],
        "errors": errors,
    }
    print(json.dumps(result, indent=2))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
