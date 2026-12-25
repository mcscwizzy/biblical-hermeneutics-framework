<!-- Thank you for contributing to PLAISIO and the Biblical Hermeneutics Framework (BHF). Read GOVERNANCE.md (Neutrality Charter) first. -->

## What does this PR do?

<!-- Brief description. Which area is affected: PLAISIO app, docs/repository, research/CKL, BHF framework module, or tooling? Target preview for normal changes; target master only for a reviewed release promotion. -->

## Type of change

- [ ] PLAISIO application, PWA, or API change
- [ ] Documentation, repository, or CI/tooling change
- [ ] Research data, CKL, curation, or provenance change
- [ ] BHF framework module addition or correction
- [ ] Other (describe)

## Sources (for any factual claim about history, language, or scholarship)

<!-- List references, or write "n/a — no new factual claims". CKL and research changes must preserve source identity and provenance. -->

## Contributor checklist

Complete the items relevant to your change and state what you verified.

- [ ] Target branch is `preview` for normal changes, or `master` only for a release promotion with the full regression and `Production release gate` passing.
- [ ] Scope is focused; docs links and documented commands were validated when docs changed.
- [ ] For BHF modules: `python tools/validate.py framework/` passes locally.
- [ ] For BHF modules: frontmatter is complete; `id` matches `<type>.<slug>` and the folder; required body sections are present and in order; `requires` / `recommends` and `[[id]]` cross-references resolve.
- [ ] Factual claims are **sourced** or **explicitly framed as uncertain** — no invented authorities.
- [ ] Divided questions present the major views fairly, labeled (consensus / majority / minority / speculative).
- [ ] **Neutrality self-check:** this content describes *method*; it does **not** tell the reader what to believe.
- [ ] For PLAISIO app/API/PWA changes: targeted Python, frontend, or GUI tests pass; private notes, vault passphrases, and withheld research are not exposed.
- [ ] For CKL, curation, or research changes: CKL integrity checks pass; publication eligibility, provenance, and review-state labels are preserved; NE-9C and NE-10 records remain read-only unless reviewed curation was requested.
- [ ] The retired `/api/bhf-commentary` routes keep HTTP 410 behavior and the active Tyndale Open Study Notes service is preserved.
- [ ] No generated databases, local study data, private records, or temporary research output are committed.

## Reviewer note

New BHF modules require **2 maintainer approvals**, one being an explicit
**neutrality + sourcing** review (see GOVERNANCE.md §3). PLAISIO application and
research-label changes should preserve public beta disclosures and review-state
labels; CKL and curation changes require provenance review.
