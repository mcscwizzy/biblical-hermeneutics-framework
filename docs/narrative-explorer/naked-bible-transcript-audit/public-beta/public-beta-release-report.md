# Naked Bible Podcast public research beta release report

- Branch: `plaisio-naked-bible-public-beta`
- Audit date: 2026-12-23
- Public beta artifact: `bhf_web/data/naked_bible_public_beta.json`
- Internal audit manifest: `docs/narrative-explorer/naked-bible-transcript-audit/public-beta/public-beta-audit.json`
- Deterministic audit/export tool: `tools/naked_bible_public_beta.py`

## Release scope

The public beta exposes a separate, clearly labeled view of the existing Naked Bible
Podcast research archive to all PLAISIO visitors without authentication. It reuses
the existing archive and consolidation records; it does not revise scholarship,
historical review decisions, publication eligibility, or rights metadata. The formal
reviewed-only catalogue `bhf_web/data/naked_bible_public.json` remains unchanged
(479 episodes, 0 reviewed observations).

Public beta research is integrated into:

- Dig Deeper passage discoveries (AI-assisted explanations drafted from the
  episode, speaker attribution, source locator, interpretive qualifications, and
  beta disclosure).
- The unified Research Library (passage scope, all-research scope, subject filters,
  source/evidence filters, and full detail navigation).
- Public research trails (14 trails with at least one eligible public beta step; only
  eligible steps are exposed, while recorded totals and withheld-step counts stay
  visible).
- Subject categories: every public beta observation maps to at least one existing
  PLAISIO subject category.

## Public beta counts

| Measure | Count |
| --- | ---: |
| Archive observations audited | 610 |
| Public beta observations | 334 |
| Public beta Scripture relationships | 1,258 |
| Episodes with public beta research | 306 |
| Public beta trails | 14 of 20 recorded trails |
| Public beta trail steps available | 52 of 134 recorded steps in those trails |
| Excluded observations | 276 |
| Formally reviewed public observations | 0 |

The separate public beta publication status is `public_beta`. Each public beta
observation keeps `review_status: "draft"` and `publication_status: "public_beta"`.
The public interface labels each record as AI-assisted public beta research, not
formally reviewed scholarship, and discloses that transcript reuse permission is
not verified. Phase 6B updated those disclosures and labels in the artifact,
service fallbacks, and interface; the counts and eligibility boundaries did not
change.

## Excluded observations

Every excluded observation is listed individually in the internal audit manifest
with all applicable reasons, its primary reason, and its audit checks. Internal
verification task text, owner decisions, and editorial workflow notes are not
exposed in the public artifact or public interface.

Primary exclusion reason counts (each excluded observation is counted once under its
first blocking reason):

| Primary reason | Excluded observations |
| --- | ---: |
| Automated source grounding not confirmed | 232 |
| Observation-specific verification task remains open | 23 |
| Recorded Scripture relationship has a grounding concern | 11 |
| Owner editorial hold or draft-inclusion decision unresolved | 4 |
| Public text contains a substantial verbatim match with the transcript | 4 |
| Scripture anchor explicitly withheld or unresolved | 2 |
| **Total** | **276** |

All applicable reason counts (an observation can have more than one blocker):

| Reason | Excluded observations |
| --- | ---: |
| Automated source grounding not confirmed | 232 |
| Recorded Scripture relationship has a grounding concern | 248 |
| Observation-specific verification task remains open | 98 |
| Owner editorial hold or draft-inclusion decision unresolved | 13 |
| Public text contains a substantial verbatim match with the transcript | 8 |
| Scripture anchor explicitly withheld or unresolved | 7 |
| Speaker attribution not confirmed against the transcript | 3 |
| No supported Scripture relationship recorded | 2 |

The 8 independent-wording exclusions were detected by comparing all public text
fields (explanation, interpretive qualifications, competing interpretations, and
comparative-literature descriptions) against the source transcript for 12-word
verbatim windows. Four of those 8 were also blocked by another primary reason.
Examples of blocked observations include `nbp438-draft-01` (owner editorial hold and
unconfirmed grounding), `nbp426-opus-02` (verbatim transcript overlap), and
`nbp005-draft-01` (relationship grounding concern and verbatim overlap). Raw
transcripts and substantial transcript excerpts are not included in the public beta
artifact.

Six recorded trails have no eligible public beta steps and are withheld entirely:
`discovery-trail-01-greek-bible-of-the-apostles`,
`discovery-trail-04-difficult-words-in-worship`,
`discovery-trail-05-day-of-atonement-patterns`,
`discovery-trail-06-chaos-sea-creation-to-new-creation`,
`discovery-trail-08-gog-bashan-and-the-far-north`, and
`discovery-trail-11-samuel-as-literature`.

## Public beta trail availability

| Trail | Title | Available | Recorded | Withheld |
| --- | --- | ---: | ---: | ---: |
| discovery-trail-02-moses-and-sinai-in-the-gospels | Sinai again: Moses and the mountain in the Gospels | 1 | 8 | 7 |
| discovery-trail-03-named-powers-behind-plague | Famine, plague and pestilence as defeated powers | 1 | 3 | 2 |
| discovery-trail-07-naming-god | What Israel called its God, and who else shared the words | 1 | 8 | 7 |
| discovery-trail-09-popular-claims-tested | Popular claims tested against the evidence | 1 | 5 | 4 |
| discovery-trail-10-reading-revelation-with-the-old-testament | Reading Revelation with the Old Testament open | 1 | 9 | 8 |
| opus-trail-01-deuteronomy32-worldview | Deuteronomy 32 and the allotted nations | 7 | 16 | 9 |
| opus-trail-02-two-powers-angel-of-yahweh | The Name, the Angel of Yahweh and a second divine figure | 8 | 15 | 7 |
| opus-trail-03-watchers-nephilim-giants | Watchers, Nephilim and giant clans | 8 | 13 | 5 |
| opus-trail-04-ane-comparison | Ancient Near Eastern comparison in practice | 5 | 9 | 4 |
| opus-trail-05-melchizedek | Melchizedek and royal priesthood | 3 | 8 | 5 |
| opus-trail-06-afterlife-sheol-gehenna | Death, Sheol, Gehenna and necromancy | 6 | 12 | 6 |
| opus-trail-07-1-samuel-text-and-history | 1 Samuel: text-critical and historical questions | 5 | 12 | 7 |
| opus-trail-08-jude-second-temple | Jude and Second Temple sources | 1 | 6 | 5 |
| opus-trail-09-servant-and-paul | Isaiah's servant and Paul's use of the Old Testament | 4 | 10 | 6 |

## Remaining limitations

- Public beta observations remain drafts. No observation is represented as formally
  reviewed scholarship, and no human editorial approval is claimed.
- Source grounding checks are automated inspection records, not completed human
  editorial approval. Observations with unconfirmed automated grounding, open
  observation-specific verification tasks, owner holds, speaker-check discrepancies,
  unresolved anchors, relationship-grounding concerns, or detected verbatim overlap
  remain excluded from the public beta.
- Transcript reuse permission is not verified. The archive records
  `transcript_reuse_not_verified` and every episode keeps
  `transcript_redistribution_rights: "unknown"`; this release does not claim that
  transcript reuse rights have been obtained.
- Public trails are partial for most trails because only eligible public beta steps
  are shown. Withheld recorded steps stay internal; the public trail records preserve
  the original recorded step count and disclose how many steps are unavailable.
- No public beta trail currently exposes all of its recorded steps, and six trails
  are not yet publicly available.
- Internal verification queue details, owner-decision records, and editorial workflow
  state remain outside the public interface.
- This release does not modify the formal reviewed-only projection, the archive,
  consolidation records, NE-9C curation records, or NE-10 passage bridge records.

## Verification

- `.venv/bin/python tools/naked_bible_public_beta.py verify` — passed; committed
  public beta artifact and audit manifest match a deterministic rebuild.
- `.venv/bin/python -m pytest tests/test_naked_bible_public_beta.py tests/test_naked_bible_public_projection.py tests/test_research_trails.py tests/test_unified_research.py tests/test_companion_context.py -q -n 2 --dist loadfile` — 62 passed, 8 skipped.
- `.venv/bin/python -m pytest tests/test_web_app.py tests/test_unified_research_route.py tests/test_vercel_ckl_index.py tests/test_vercel_packaging.py tests/test_public_cache.py tests/test_naked_bible_editorial_preview.py tests/test_naked_bible_consolidation.py tests/test_naked_bible_reconciliation.py tests/test_naked_bible_research.py tests/test_unified_research_performance.py -q -n 2 --dist loadfile` — 157 passed, 56 skipped.
- `node --test tests/frontend/*.test.js` — 279 passed.
- `.venv/bin/python tools/validate.py framework/` — passed (94 modules valid).
- `BHF_GUI_ARTIFACTS_DIR="$PWD/tests/gui/artifacts/public-beta" .venv/bin/python -m pytest -q -s "tests/gui/test_naked_bible_catalog.py::test_naked_bible_catalog_acceptance[light-390-844-True]" --maxfail=1` — passed; mobile-width Chrome check of the public beta catalogue status.
- `BHF_GUI_ARTIFACTS_DIR="$PWD/tests/gui/artifacts/public-beta" .venv/bin/python -m pytest -q -s tests/gui/test_naked_bible_public_beta_journey.py --maxfail=1`
  — 2 passed; desktop Chrome (1365×900) and mobile Chrome (390×844) journeys select
  John 10:34, open Dig Deeper, open Naked Bible 109, follow “Open the full research
  record”, verify speaker attribution, episode/source locator, beta disclosure,
  verification status, qualification, and official source links, then return to
  John 10:34 with the verse still selected.
- `node --test tests/frontend/resource-router.test.js` — 41 passed, including the
  Naked Bible discovery detail full-record heading and focus behavior.
- Phase 6A follow-up fixed the “Open the full research record” control for Naked
  Bible discovery details. The Naked Bible detail renderer now adds the
  `Full research record` heading target used by canonical and archaeology details,
  so the control scrolls to and focuses the full record instead of doing nothing.
  This is covered by `tests/frontend/resource-router.test.js` and the permanent
  Chrome regression test `tests/gui/test_naked_bible_public_beta_journey.py`.

Packaging updated for the new runtime artifact: `MANIFEST.in`, `vercel.json`
(`functions["bhf_web/app.py"].includeFiles`), and `tests/test_vercel_ckl_index.py`.
The service worker bypasses HTTP caching for public observation detail routes, as it
already does for research library, trails, and local preview data. Phase 6B bumped
the service-worker shell cache to `v73` so updated labels, feedback links, and
first-class CKL review-state text replace cached assets after deployment.
