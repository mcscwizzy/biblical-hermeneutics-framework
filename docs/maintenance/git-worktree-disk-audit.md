# Git worktree, branch, and disk usage audit

Date: 2026-12-22

This is a read-only audit report. No branch, worktree, container, image,
volume, or cache was deleted, pruned, or modified. Every cleanup action below
needs explicit owner approval.

## 1. Local branches

- Local branches: 140.
- Merged into `master`: 121 (excluding the current branch).
- Not merged into `master`: 19.
  - `apply/ckl-geography-production-2026-10-06`
  - `feat/ckl-geography-apply-implementation`
  - `feat/ckl-geography-runtime-rebuild-design`
  - `feat/ed5-discovery-experience`
  - `feat/genesis-commentary-genesis1-corrective-refresh`
  - `feat/native-mobile-app`
  - `fix/commentary-renderer-selection-sufficiency`
  - `plaisio-claude-editorial-review`
  - `plaisio-editorial-research-preview`
  - `plaisio-interactive-research-trails`
  - `plaisio-naked-bible-content`
  - `plaisio-phase5-release-candidate` (current release candidate)
  - `plaisio-research-consolidation`
  - `plaisio-research-performance`
  - `plaisio-research-reconciliation`
  - `plaisio-unified-navigation`
  - `plaisio-unified-navigation-audit`
  - `plaisio-unified-research-library`
  - `release/ne11f-final-verification`

Recommendation: review the merged branches and delete them only after owner
approval. Keep the 19 unmerged branches until each is reviewed or merged.

## 2. Registered worktrees

- Registered worktree records: 43.
- Records whose directory is missing and marked `prunable`: 26 (mostly under
  `/tmp/`).
- Existing worktrees with measurable size:

| Size | Worktree |
| ---: | --- |
| 5.5 GiB | Main checkout `Documents/github/biblical-hermeneutics-framework` |
| 789 MiB | `~/.codex/worktrees/2070/biblical-hermeneutics-framework` |
| 786 MiB | `~/.codex/worktrees/eace/biblical-hermeneutics-framework` |
| 738 MiB | `.superpowers/sdd/worktrees/ckl-geography-apply-implementation` |
| 736 MiB | `.superpowers/sdd/worktrees/ckl-geography-apply-baseline` |
| 682 MiB | `.superpowers/sdd/worktrees/genesis-g3-nations-babel` |
| 631 MiB | `.worktrees/plaisio-phase5-release-candidate` |
| 623 MiB | `~/.codex/worktrees/7756/biblical-hermeneutics-framework` |
| 618 MiB | `~/.codex/worktrees/b6ab/biblical-hermeneutics-framework` |
| 618 MiB | `~/.codex/worktrees/5c57/biblical-hermeneutics-framework` |
| 568 MiB | `.superpowers/sdd/worktrees/ckl-geography-vercel` |
| 567 MiB | `.superpowers/sdd/worktrees/ckl-geography-runtime-rebuild-design` |
| 547 MiB | `/tmp/plaisio-research-performance` |
| 536 MiB | `/tmp/bhf-plaisio-unified-navigation` |
| 300 MiB | `.superpowers/sdd/worktrees/bhf-companion-ui-modernization-01` |
| 265 MiB | `/tmp/plaisio-unified-research-library` |
| 133 MiB | `~/.codex/worktrees/54fb/biblical-hermeneutics-framework` |

Recommendation: confirm that no work is pending in each existing worktree, then
remove unneeded worktrees with `git worktree remove`. `git worktree prune`
would clear the 26 stale records only after approval.

## 3. Large ignored directories in the main checkout

| Size | Directory |
| ---: | --- |
| 3.6 GiB | `.superpowers/` (agent worktrees under `.superpowers/sdd/worktrees/`) |
| 631 MiB | `.worktrees/` |
| 377 MiB | `.git/` |
| 308 MiB | `.bhf/` |
| 190 MiB | `.bhf-data/` |
| 100 MiB | `.venv/` |
| 94 MiB | `dist/` |
| 76 MiB | `build/` |
| 604 KiB | `bhf_agent/chapter_commentary/` (ignored legacy directory) |

The release-candidate worktree also contains ignored runtime and test caches:
`.bhf-data/` (188 MiB), `.pytest_cache/` (125 MiB, including prepared CKL and
study database fixtures), and `.bhf/` (122 MiB). These prepared caches prevent
expensive database rebuilds and must not be removed for disk space without
approval.

## 4. Docker disk usage

`docker system df` reported:

| Type | Total | Active | Size | Reclaimable |
| --- | ---: | ---: | ---: | ---: |
| Images | 19 | 3 | 19.49 GB | 5.898 GB (30%) |
| Containers | 3 | 3 | 1.714 GB | 0 B |
| Local volumes | 32 | 0 | 13.86 GB | 13.86 GB (100%) |
| Build cache | 0 | 0 | 0 B | 0 B |

Recommendation: review image and volume names before any `docker image prune`
or `docker volume prune`. Do not prune active containers or named volumes that
hold study data.

## 5. Untracked local files on the original checkout

- Modified tracked file: `bhf_web/static/study-companion.js` (pre-existing
  user change; preserved).
- Untracked chat export: `freebuff-chat-2026-12-18T17-24-52.287Z.md` (preserved
  and now matched by the `freebuff-chat-*.md` ignore rule).
- Ignored local state: `.env`, `.agents/`, `.freebuff/`, `.bhf-data/jobs.sqlite*`,
  `.bhf-data/.../renderer-qualification-gpt-5.6-sol-input.zip`, and
  `bhf_agent/chapter_commentary/` (preserved).

None of these files were added to Git or deleted.
