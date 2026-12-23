# PLAISIO Phase 5D publication-readiness report

Editorial decisions authorize draft inclusion and local preview. They do not establish publication eligibility or complete factual verification.

## Current archive

- Observations: 610 (3 added to the 607-record baseline).
- Scripture relationships: 2351.
- Biblical books represented: 61; chapters represented: 772 (three additional chapters are represented by the newly linked draft research).
- Research trails: 20; active trail steps: 172.
- Outstanding verification tasks: 121 remain open; no task was closed by an editorial decision.
- Owner decisions implemented for draft inclusion: 13.
- Reviewed, publication-eligible observations: unchanged; the local preview labels all included records as drafts.

The additive ledger records the thirteen owner approvals for draft inclusion: [Phase 5D owner decisions](phase5d-owner-decisions.jsonl). Earlier audit ledgers remain available as historical review artifacts.

## Decision-linked open checks

- HD-002: ritual-sex reconstruction remains disputed; the captive context does not make the historical rationale a moral justification.
- HD-004: intermediate-state argument and comparative evidence remain subject to review; purgatory and the intermediate state are distinct questions.
- HD-009: human listening at episode 386, 11:07–11:16, and direct review of the 4Q372 interpretation remain open.
- HD-014: the human-judge and divine readings of *elohim* remain qualified interpretations; the Greek rendering does not settle every Hebrew use.
- HD-015: competing Romans 2:22 translations remain visible; 2 Maccabees is comparative literature, not a fabricated Scripture relationship.
- HD-019: the Greek apparatus sigla remain unchecked; Saul is not assigned a definitive age.
- HD-020: specialist verification of *timaō* and *epitimaō* remains required.

## Production and rights gates

The public catalogue projection remains unchanged. Draft observations are available only when `BHF_LOCAL_EDITORIAL_PREVIEW=1` is set on a non-production local server. Production runtimes fail closed. Preview responses are excluded from service-worker/API cache paths and carry `Cache-Control: no-store`. Transcript redistribution rights remain unverified, and existing review, rights, and publication gates are unchanged.

Launch the local preview from the repository root with:

```sh
BHF_ENVIRONMENT=local BHF_LOCAL_EDITORIAL_PREVIEW=1 .venv/bin/uvicorn bhf_web.app:app --host 127.0.0.1 --port 8080
```

Open `http://127.0.0.1:8080/research/naked-bible/editorial-preview` for the general collections. Passage-linked drafts appear in the Study Companion when a matching passage is selected.

No new external scholarly research, transcript extraction, or corpus-wide audit was performed for this implementation.
