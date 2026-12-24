# Naked Bible Podcast community beta coverage report

- Release status: `community_beta`
- Audit date: 2026-12-23
- Public artifact: `bhf_web/data/naked_bible_public_beta.json` and `bhf_web/data/naked_bible_community_beta.json`
- Audit manifest: `docs/narrative-explorer/naked-bible-transcript-audit/community-beta/community-beta-audit.json`
- Deterministic tool: `tools/naked_bible_public_beta.py` (`tools/naked_bible_community_beta.py` wrapper)

## Before and after coverage

| Measure | Before (public beta) | After (community beta) |
| --- | ---: | ---: |
| Archived observations accounted | 610 | 610 |
| Observations publicly discoverable | 334 | 610 |
| Previously withheld observations included | 0 | 276 |
| Excluded or withheld observations | 276 | 0 |
| Scripture relationships accounted | 1258 | 2351 |
| Episodes with research available | 306 | 455 |
| Research trails available | 14 | 20 |
| Recorded trail steps available | 52 | 172 |
| Recorded trail steps still withheld | 120 | 0 |
| Placeholder records required for unexposable content | 0 | 0 |
| Transcript-overlap corrections applied | 0 | 8 |

## Observation accounting

All 610 archived draft observations are present in the public artifact and the audit manifest. Of these, 334 were previously public beta observations and 276 were previously withheld observations now included in the `community_review` collection. Every observation keeps `review_status: draft` and is labeled AI-assisted, not formally reviewed scholarship.

## Scripture relationship accounting

All 2351 recorded Scripture relationships are retained on their observations and carry an explicit association label:

| Association status | Count | Meaning |
| --- | ---: | --- |
| Confirmed in transcript (automated check) | 1678 | Direct relationship types supported by the recorded automated transcript check. |
| Proposed or interpretive | 626 | Interpretive associations, comparative contexts, literary-theological connections, editorial anchors, or book-only support. |
| Disputed or not found in transcript | 47 | Recorded automated check status `not_found_in_transcript`. |
| **Total** | **2351** | |

## Episode accounting

455 of 479 episodes have at least one existing summarized observation exposed. The remaining 24 episodes have no summarized research observations in the archive (non-research episodes or awaiting source material) and remain catalogue-only; no new scholarly content was generated.

## Research trail accounting

| Trail | Before available | After available | Recorded steps | Deferred entries |
| --- | ---: | ---: | ---: | ---: |
| discovery-trail-01-greek-bible-of-the-apostles | 0 | 8 | 8 | 1 |
| discovery-trail-02-moses-and-sinai-in-the-gospels | 1 | 8 | 8 | 0 |
| discovery-trail-03-named-powers-behind-plague | 1 | 3 | 3 | 1 |
| discovery-trail-04-difficult-words-in-worship | 0 | 7 | 7 | 2 |
| discovery-trail-05-day-of-atonement-patterns | 0 | 5 | 5 | 0 |
| discovery-trail-06-chaos-sea-creation-to-new-creation | 0 | 8 | 8 | 0 |
| discovery-trail-07-naming-god | 1 | 8 | 8 | 1 |
| discovery-trail-08-gog-bashan-and-the-far-north | 0 | 3 | 3 | 3 |
| discovery-trail-09-popular-claims-tested | 1 | 5 | 5 | 4 |
| discovery-trail-10-reading-revelation-with-the-old-testament | 1 | 9 | 9 | 2 |
| discovery-trail-11-samuel-as-literature | 0 | 7 | 7 | 0 |
| opus-trail-01-deuteronomy32-worldview | 7 | 16 | 16 | 2 |
| opus-trail-02-two-powers-angel-of-yahweh | 8 | 15 | 15 | 0 |
| opus-trail-03-watchers-nephilim-giants | 8 | 13 | 13 | 4 |
| opus-trail-04-ane-comparison | 5 | 9 | 9 | 4 |
| opus-trail-05-melchizedek | 3 | 8 | 8 | 1 |
| opus-trail-06-afterlife-sheol-gehenna | 6 | 12 | 12 | 5 |
| opus-trail-07-1-samuel-text-and-history | 5 | 12 | 12 | 7 |
| opus-trail-08-jude-second-temple | 1 | 6 | 6 | 4 |
| opus-trail-09-servant-and-paul | 4 | 10 | 10 | 0 |
| **Total (20 trails)** | **52** | **172** | **172** | **41** |

Every recorded trail step is present and carries its observation review label (`public_beta` or `community_review`, both not formally reviewed). Deferred entries are preserved separately; entries without an exposed observation are marked as placeholders (36 placeholder deferred entries).

## Transcript overlap corrections

8 observations had public text that matched the official transcript in 12-word windows. Their public projection was shortened with an explicit editorial marker before publication; the archive record is unchanged. Affected observation IDs: `nbp005-draft-01`, `nbp041-draft-01`, `nbp047-draft-01`, `nbp143-draft-01`, `nbp343-draft-01`, `nbp385-draft-01`, `nbp414-draft-01`, `nbp426-opus-02`.

## Placeholders

Observations requiring a content placeholder: 0. Every archived observation has a retained summary that is either preserved verbatim or corrected for transcript overlap, so no observation content is replaced by a placeholder. Deferred trail entries without an exposed observation are explicitly marked as placeholders.

## Labels and review integrity

- No observation or trail is represented as formally reviewed; all keep `review_status: draft`.
- Human editorial approval remains `not_reviewed`; transcript reuse permission remains `transcript_reuse_not_verified`; transcript content is not included.
- Existing summaries, speaker attribution, source locators, qualifications, competing interpretations, comparative literature, and official episode/transcript links are preserved.
