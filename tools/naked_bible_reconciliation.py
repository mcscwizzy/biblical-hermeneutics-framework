"""Replay Phase 5C.8 field decisions in memory, refusing conflicts."""

import json
import subprocess
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs/narrative-explorer/naked-bible-transcript-audit"
DECISIONS = AUDIT / "reconciliation"
ARCHIVE = Path("framework/research/naked_bible/archive.json")


def records(filename):
    with (DECISIONS / filename).open(encoding="utf-8") as stream:
        yield from map(json.loads, stream)


def reconcile(manifest):
    """Apply once or resume. Never mutate the caller's copy or overwrite other edits."""
    result = deepcopy(manifest)
    observations = {row["id"]: row for row in result["observations"]}
    for change in records("reconciliation-ledger.jsonl"):
        oid = change["observation_id"]
        if change["classification"] == "addition" and oid not in observations:
            observations[oid] = {}
            result["observations"].append(observations[oid])
        target = observations[oid] if oid else result
        *parents, field = change["field"].split(".")
        for parent in parents:
            target = target[parent]
        if target.get(field) == change["revised"]:
            continue
        if target.get(field) != change["original"]:
            raise ValueError(f"Conflicting edit to {oid or 'archive'} {field}")
        target[field] = change["revised"]
    return result


def main():
    baseline = json.loads(subprocess.check_output(
        ["git", "show", f"f2e91754:{ARCHIVE}"], cwd=ROOT
    ))
    expected = json.loads(subprocess.check_output(
        ["git", "show", f"9919ad14:{ARCHIVE}"], cwd=ROOT
    ))
    if reconcile(baseline) != expected or reconcile(expected) != expected:
        raise SystemExit("Replay differs from the Phase 5C.8 draft.")
    print("Baseline replay and second application match 9919ad14.")


if __name__ == "__main__":
    main()
