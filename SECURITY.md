# Security policy

PLAISIO is an open-source Bible study workspace. This policy covers the web
application in this repository, its Docker and Vercel deployment configurations,
the service worker, packaging, and local maintainer interfaces. It does not
authorize testing against third-party services or data sources referenced by
the application.

## Report a vulnerability

Report suspected vulnerabilities privately. Do not open a public GitHub issue,
pull request, or discussion for a suspected vulnerability, and do not include
credentials, private notes, personal study data, or other sensitive content in
a public report.

Preferred channel: the repository's **Security → Report a vulnerability** flow
(GitHub private vulnerability reporting) for `mcscwizzy/plaisio`, when enabled
by the repository owner:

<https://github.com/mcscwizzy/plaisio/security/advisories/new>

At the Phase 6D audit on 2026-12-23, GitHub reported private vulnerability
reporting as disabled for this repository. Until the owner enables it, use the
maintainer's public GitHub profile (`mcscwizzy`) to request a private contact
channel; do not open a public issue with vulnerability details.

Include:

- the affected version, branch, or deployment mode;
- the endpoint, page, or file involved;
- steps to reproduce with synthetic data or credentials only;
- the impact you observed or believe is possible;
- any proof-of-concept details needed to confirm the issue.

## Scope and safe testing

Please test only:

- an isolated local instance that you run yourself;
- a preview deployment that you control or are explicitly authorized to test;
- source code and configuration in this repository.

Do not perform destructive testing, denial-of-service testing, intrusive
scanning, credential stuffing, or testing against the production deployment or
third-party providers. Do not access another person's data, change account or
repository settings, or publish details before a fix is available.

## Supported versions

Security fixes are maintained on the `master` branch for the current release.
Older snapshots, archived research inputs, and historical tags are retained for
provenance and may not receive fixes.

## Response

The maintainer will acknowledge a private report when possible, assess the
impact, and coordinate a fix and disclosure. Timelines depend on severity and
on the availability of the maintainer; this open-source project does not offer
a paid support or bug-bounty program.

## Deployment security

The production security architecture and environment flags are documented in
[Production security architecture](docs/security/production-security-architecture.md).
The latest audit findings and owner actions are in
[Phase 6D security findings](docs/security/phase6d-security-findings.md).
