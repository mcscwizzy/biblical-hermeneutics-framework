# PLAISIO Phase 6C community beta release acceptance

Date: 2026-12-23

Branch: `plaisio-phase6c-community-beta-release-acceptance` (targeting `master`)

This report records the Phase 6C release acceptance for the Naked Bible community
beta. The acceptance work did not change scholarly content, CKL objects, NE-9C
curation records, NE-10 passage bridge records, or the reviewed-only projection.

## 1. Acceptance checklist

| Requirement | Verification | Result |
| --- | --- | --- |
| Previously withheld observations appear in Dig Deeper. | Desktop (1365×900) and mobile (390×844) browser acceptance selects Genesis 17:23 and opens the previously withheld `nbp004-draft-01` observation in Dig Deeper. The entry shows its community review label, previously withheld disclosure, and interpretive limit. | Passed |
| Community review labels and feedback links work. | The Dig Deeper entry, complete research detail (`Review label`, `Community review disclosure`, `Community review reasons`), Research Library records, and episode catalogue show distinct community review labels. The app footer and catalogue page each expose the four GitHub issue-form links (`app-bug`, `scripture-association`, `source-attribution`, `research-inaccuracy`) with `target="_blank"` and `rel="noopener noreferrer"`. | Passed |
| Confirmed, proposed, and disputed associations are visibly differentiated. | Selecting 1 Corinthians 3:16 shows three Dig Deeper entries with distinct labels: `Disputed association · not formally reviewed`, `Proposed association · Literary-theological connection`, and `Confirmed association (automated transcript check) · Supporting Scripture`. Research Library references and trail step Scripture lists also show association review labels. | Passed |
| Disputed associations are not presented as established facts. | The disputed Dig Deeper entry carries the disputed label, the community review label, and the `Limit:` disclosure. Its complete detail records the relationship as `disputed` with `Disputed association · not found in transcript · not formally reviewed`. | Passed |
| Research Library review-status filtering works. | The Community Review collection filter returns `276 matching research records`; every visible record is labeled `AI-assisted community review · not formally reviewed scholarship` and shows the community review research notice, with no public beta-only records mixed in. | Passed |
| Previously withheld research trails open correctly. | The Research Trails search finds `The Greek Bible of the apostles`, shows `8 of 8 ordered steps available`, opens the trail reader with `8 of 8 available in community beta`, loads step 1 with its community review label and proposed association label, and moves to step 2. | Passed |
| Deferred trail placeholders are clearly identified. | The opened trail shows `Deferred steps not linked in this trail` and `Placeholder · archived content cannot responsibly be exposed pending editorial review`. | Passed |
| Existing public beta research remains accessible. | Genesis 17:23 still shows `nbp286-draft-01` in Dig Deeper as `Public beta · AI-assisted · not formally reviewed`. Its complete detail retains the public beta disclosure, source links, Scripture relationships, and `Transcript reuse permission is not verified.` The existing public beta journey regression also passes at desktop and mobile widths. | Passed |

## 2. Acceptance adjustments

The acceptance review added small presentation and compatibility fixes:

- Dig Deeper relationship labels now distinguish all three association states,
  including proposed associations for every relationship type and confirmed
  associations with the automated transcript-check wording.
- Research Library record references include the recorded association status
  label, so disputed or proposed relationships are not shown as plain links.
- Trail step Scripture lists show the recorded association review label for
  confirmed, proposed, and disputed relationships, with a visible chip style.
- The service worker bypasses HTTP caching for the community review collections
  endpoint in addition to the existing research library, trail, and observation
  detail routes.
- Added the Phase 6C desktop and mobile browser acceptance tests in
  `tests/gui/phase6c/test_phase6c_release_acceptance.py`, plus focused frontend
  and packaging assertions.

## 3. Verification results

Commands were run in the project virtual environment on 2026-12-23.

| Check | Command | Result |
| --- | --- | --- |
| Phase 6C browser acceptance (desktop and mobile) | `.venv/bin/python -m pytest -q -s tests/gui/phase6c/test_phase6c_release_acceptance.py` | **8 passed** in 44.89 s |
| Existing public beta browser journey and catalogue regression | `.venv/bin/python -m pytest -q -s tests/gui/test_naked_bible_public_beta_journey.py tests/gui/test_naked_bible_catalog.py -k "journey or (light and (390 or 1365))"` | **4 passed**, 2 deselected in 36.20 s |
| Existing research trail browser regression | `.venv/bin/python -m pytest -q -s tests/gui/phase5d6/test_research_trails.py -k "dig_deeper_round_trip or explore_trail_library"` | **2 passed**, 8 deselected in 15.08 s |
| Frontend unit and service-worker tests | `node --test tests/frontend/*.test.js` | **283 passed** in 0.64 s |
| Affected Python backend, research, packaging, and service-worker tests | `.venv/bin/python -m pytest -q tests/test_naked_bible_public_beta.py tests/test_naked_bible_public_projection.py tests/test_research_trails.py tests/test_unified_research.py tests/test_unified_research_route.py tests/test_vercel_ckl_index.py tests/test_vercel_packaging.py tests/test_web_app.py tests/test_public_beta_feedback.py` | **138 passed**, 55 skipped, 4 subtests passed in 47.43 s |
| Deterministic artifact verification | `.venv/bin/python tools/naked_bible_public_beta.py verify` and `.venv/bin/python tools/naked_bible_community_beta.py verify` | exit 0 for both |
| Package build and artifact inclusion | `.venv/bin/python -m build --no-isolation`; checked wheel and sdist members | Built sdist and wheel; `bhf_web/data/naked_bible_public_beta.json`, `bhf_web/data/naked_bible_community_beta.json`, and `bhf_web/static/sw.js` are present in both |

## 4. Production packaging and service-worker compatibility

- `MANIFEST.in` includes `bhf_web/data/naked_bible_community_beta.json`.
- `vercel.json` includes both Naked Bible beta artifacts in the application
  function `includeFiles`; the committed community beta artifact equals the
  public beta artifact and retains `review_status: "draft"` and
  `transcript_content_included: false`.
- The service worker shell cache is `v74`; its precached assets match the
  versioned assets referenced by the templates and stylesheets.
- Research library, trail list and detail, public observation detail, and
  community review collection responses use network-only no-store handling so
  they do not enter HTTP or offline caches.
- The packaged wheel and sdist both contain the community beta runtime artifact
  and service worker.

## 5. Not run and limitations

- The full non-GUI, framework, CKL, and full GUI suites were not rerun; only
  the affected tests above were run.
- No deployment, Vercel publish, or merge was performed.
- Feedback links point to external GitHub issue forms; the acceptance test
  verifies their links, templates, and safe external-link attributes without
  opening GitHub or creating an issue.
- This acceptance branch is pending review and merge into `master`.
