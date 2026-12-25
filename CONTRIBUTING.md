# Contributing to PLAISIO and BHF

Thank you for helping build PLAISIO, the Bible study workspace, and the
open-source Biblical Hermeneutics Framework (BHF) behind it. PLAISIO is the
application; BHF is the underlying hermeneutical framework; the Canonical
Knowledge Library (CKL) is the authoritative research library. There are 66
books and many historical, literary, and language topics to cover —
contributions are very welcome. See the [documentation index](docs/README.md)
for audience-based guides.

## Report a problem with PLAISIO

Use the GitHub issue forms to report public beta problems. Do not include
private notes, highlights, vault passphrases, or personal study records.

- **Application bug** — a reader, Study Companion, research library, trail,
  notes, PWA, or offline defect. Include the page, device or browser, steps to
  reproduce, and what you expected.
- **Incorrect Scripture association** — a passage or research record connected
  to the wrong Scripture reference or an unsupported connection. Include the
  record or page and a source when available.
- **Source attribution concern** — missing, incorrect, or unclear attribution,
  provenance, or rights information.
- **Research inaccuracy** — a factual or interpretive problem in a research
  record. Quote the text and include supporting sources.
- **Module correction** — a factual error in an existing framework module.
  A source is required.

Issue templates are in [`.github/ISSUE_TEMPLATE/`](.github/ISSUE_TEMPLATE/).
Issue reports are public; remove personal information before submitting.

Before anything else, read the **[Neutrality Charter](GOVERNANCE.md#1-neutrality-charter-the-constitution)**.
It is the one rule everything else serves: *BHF teaches method, never doctrine.*

For a complete source checkout, provider setup, database build, and test
workflow, see the [local build guide](docs/local-development.md).

## Ways to contribute

- **Report a PLAISIO bug or research concern** through the issue forms above.
- **Add a module** (a genre, book, context, or language module).
- **Correct a factual error** in an existing module (open a *Module correction*
  issue and include a source).
- **Improve docs, examples, or rubrics.**
- **Improve the tooling** (`tools/`) or the deterministic web application
  (`bhf_web/`).

## Adding or editing a module

1. **Pick the category** and copy its template:
   - Genre → [`framework/genres/_TEMPLATE.md`](framework/genres/_TEMPLATE.md)
   - Book → [`framework/books/_TEMPLATE.md`](framework/books/_TEMPLATE.md)
   - Context → [`framework/context/_TEMPLATE.md`](framework/context/_TEMPLATE.md)
   - Language → [`framework/language/_TEMPLATE.md`](framework/language/_TEMPLATE.md)
2. **Name the file** in kebab-case (e.g., `honor-shame.md`) and set the module
   `id` as `<type>.<slug>` (e.g., `context.honor-shame`). See the
   [module spec](docs/module-spec.md).
3. **Fill every required section.** Follow the [style guide](docs/style-guide.md)
   (American English, plain language, second-person instructions to the AI).
4. **Declare dependencies** (`requires` / `recommends`) and an approximate
   `tokens` count.
5. **Validate locally** (use a virtualenv if `pip` reports a PEP 668
   "externally-managed-environment" error — see
   [`tools/README.md`](tools/README.md)):
   ```bash
   pip install -r tools/requirements.txt
   python tools/validate.py framework/
   ```
6. **Open a pull request** targeting `preview` using the PR template. Do not
   push directly to `preview` or `master`.

## Branch and release process

Both `preview` and `master` are protected branches. All changes go through pull
requests.

- **`preview`** is the integration branch. Open normal feature, fix,
  documentation, and dependency PRs against `preview`. The standard `Validate`,
  `GUI tests`, and `WebKit Safari and PWA research tests` checks run once and
  are required before merge.
- **`master`** is the production branch. Open a promotion PR from `preview` to
  `master` when a release is ready. Every PR targeting `master` runs the full
  release regression with all mandatory jobs and the fail-closed
  `Production release gate` check. There are no label or branch exceptions.
- Dependabot targets `preview`, so dependency updates use the standard preview
  checks. Vercel preview deployments stay automatic; production deployments are
  automatic only after an approved merge into protected `master`.

See [release management](docs/release-management.md) for the workflow details
and exact required status check names. Do not merge or deploy without passing the
production release gate.

## PR checklist

Complete the items relevant to your change and state what you verified in the
PR description:

- [ ] Pull request targets `preview` (or `master` only for a reviewed release
      promotion); required checks pass; changes do not bypass the release gate.
- [ ] Scope is focused; documentation links and documented commands were
      validated when docs changed.
- [ ] For BHF modules: `python tools/validate.py framework/` passes,
      frontmatter is complete and the `id` matches `<type>.<slug>`, all required
      body sections are present, `requires` / `recommends` reference real module
      IDs, and cross-references (`[[id]]`) resolve.
- [ ] Factual claims (history, language, scholarship) are **sourced** or
      **explicitly framed as uncertain** — no invented authorities.
- [ ] Divided questions present the major views fairly and labeled
      (consensus / majority / minority / speculative).
- [ ] **Neutrality self-check:** *Does this content tell the reader what to
      believe?* If yes, rewrite it as method.
- [ ] For PLAISIO app, API, or PWA changes: targeted Python, frontend, or GUI
      tests pass; private study data and withheld research are not exposed.
- [ ] For CKL, curation, or research changes: provenance, source identity, and
      publication eligibility are preserved; CKL integrity checks pass; NE-9C
      and NE-10 records remain read-only unless the task explicitly requests
      reviewed curation.
- [ ] The retired `/api/bhf-commentary` routes keep HTTP 410 behavior and the
      active Tyndale Open Study Notes service is preserved.

## Review

New modules require **2 maintainer approvals**, one being an explicit
neutrality + sourcing review (see [GOVERNANCE.md](GOVERNANCE.md#3-review-process)).
Be patient and responsive to review feedback — the bar is high on purpose.

## Documentation changes

Verify relative Markdown links and documented commands after editing docs.
Keep public research labels accurate: CKL scholarship with its recorded review
state, AI-assisted public beta research observations (not formally reviewed
scholarship), and catalogue-only podcast episodes are different states. Do not
publish withheld research observations or revise scholarly claims without
evidence and editorial review.

## Release and packaging changes

If your PR touches `pyproject.toml`, `MANIFEST.in`, the CKL version command, or
bundled JSON data, also verify:

- `python -m build`
- `ckl-version`
- Installing the built wheel in a clean environment still loads
  `CanonicalLibrary.load_default()`

## Tone

Disagreements about *method* are healthy. This is not a venue for advancing or
attacking any tradition's doctrine. See the [Code of Conduct](CODE_OF_CONDUCT.md).
