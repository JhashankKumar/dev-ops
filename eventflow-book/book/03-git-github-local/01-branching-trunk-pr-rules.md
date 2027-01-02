# Phase 03 • Page 3.1 — Branching, Trunk-Based Workflow & PR Rules

> **Goal:** Configure a fast, low-conflict GitHub workflow for EventFlow using short-lived branches, Conventional Commits, `CODEOWNERS`, and strict branch protection on `main`.

## Why This Workflow Matters

In trunk-based development, `main` is the shared trunk: work is integrated there in small changes rather than held on long-lived branches. Short-lived feature branches and pull requests give changes a review and automated checks before they reach the protected trunk. This keeps integration frequent and makes each change easier to understand and review.

The branch rules below describe the team contract; the commands then configure local Git defaults, repository ownership and review files, and GitHub protection. Follow the governance steps in a repository where you have permission to make these changes.

---

## Mental Model / Visual Diagram

The diagram shows one feature branch returning to `main` through a pull request after the listed checks and approval. The table makes the expected branch names, lifetimes, and merge rules explicit.

```text
main ──●──●──────────────────────────────────────────● (squash merge) ──● tag v0.4.0
           \                                        /
            └── feat/seat-lock-ttl (< 2 days) ──PR─┘ (gitleaks + CI + 1 approval)
```

![EventFlow Trunk-Based Git and PR Protection Gates](../../assets/diagrams/phase-03/git-trunk-pr-workflow.svg)

| Branch Type | Naming Pattern | Lifetime | Merge Rule |
| --- | --- | --- | --- |
| Main trunk | `main` | Permanent | Protected; PR + green CI + squash only |
| Feature | `feat/<short-scope>` | `< 2 days` | Rebase onto `main`, open small PR |
| Fix / Hotfix | `fix/<issue-slug>` | `< 1 day` | Include regression test in same PR |
| Infra / Docs | `chore/<topic>` or `docs/<topic>` | `< 2 days` | Reviewed by platform owner |

---

## Hands-On Implementation

Work through these settings before starting the daily branch flow. They establish consistent local behavior and put review responsibilities and merge requirements in place.

### 1. Configure Safe Local Git Defaults

These defaults make new repositories start on `main`, rebase when pulling, prune deleted remote branches, reuse recorded conflict resolutions, and use the named commit template.

```bash
git config --global init.defaultBranch main
git config --global pull.rebase true
git config --global fetch.prune true
git config --global rerere.enabled true
git config --global commit.template .gitmessage
```

### 2. Add `.github/CODEOWNERS` and Pull Request Template

`CODEOWNERS` routes changes to the appropriate reviewers, while the pull request template prompts authors to describe impact and verification. The commands write both files under the EventFlow repository.

```bash
mkdir -p eventflow/.github
cat <<'EOF' > eventflow/.github/CODEOWNERS
# Default owner for EventFlow monorepo
*                           @eventflow/platform

# Critical delivery & production paths
/infra/                     @eventflow/platform
/k8s/                       @eventflow/platform
/.github/workflows/         @eventflow/platform
/apps/booking-api/          @eventflow/backend
/apps/ticket-worker/        @eventflow/backend
/apps/web/                  @eventflow/frontend
EOF

cat <<'EOF' > eventflow/.github/pull_request_template.md
## Summary
<!-- What changed and why? Keep PRs under ~400 lines where possible. -->

## EventFlow Impact
- [ ] `web` (`:3000`)
- [ ] `booking-api` (`:4000`)
- [ ] `ticket-worker` (`:5000`)
- [ ] Database schema / Redis contract
- [ ] Infra / CI / docs only

## Verification Checklist
- [ ] Pre-commit hooks passed (`gitleaks`, `shellcheck`)
- [ ] Local health & smoke test passed
- [ ] Rollback plan noted (if schema or config changed)
EOF
```

### 3. Branch Protection Settings (Apply via GitHub UI or `gh api`)

Branch protection makes the review and quality gates enforceable on `main`, rather than relying on contributors to remember them. The API request requires the named status checks, one approving review, code-owner review, and linear history, while disallowing force pushes and deletions.

```bash
# Require PR review, linear history, and status checks on main
# Replace <OWNER>/<REPO> with your GitHub repository path.
gh api --method PUT repos/<OWNER>/<REPO>/branches/main/protection \
  -H "Accept: application/vnd.github+json" \
  --input - <<'EOF'
{
  "required_status_checks": {
    "strict": true,
    "contexts": ["lint", "test", "gitleaks"]
  },
  "enforce_admins": true,
  "required_pull_request_reviews": {
    "required_approving_review_count": 1,
    "dismiss_stale_reviews": true,
    "require_code_owner_reviews": true
  },
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false,
  "required_linear_history": true
}
EOF
```

### 4. Daily Feature Branch Flow

With the repository policy in place, this example updates the local trunk, creates a short-lived feature branch, stages the relevant API path, records a Conventional Commit, publishes the branch, and opens a draft pull request.

```bash
git checkout main && git pull --rebase origin main
git checkout -b feat/seat-lock-ttl
git add apps/booking-api/
git commit -m "feat(booking-api): add configurable Redis seat lock TTL"
git push -u origin feat/seat-lock-ttl
gh pr create --fill --draft
```

---

## Verification Checklist

Run these checks after completing the example. The status and log show the current branch and recent commit; the final test confirms the two governance files exist at the paths used above. The sample output is illustrative.

```bash
git status -sb
git log --oneline -n 3
test -f eventflow/.github/CODEOWNERS && test -f eventflow/.github/pull_request_template.md && echo "PASS: GitHub governance files present"
```

Together, the expected output indicates that the feature branch tracks its remote counterpart, the example commit is present, and both GitHub governance files were created. It does not by itself verify the GitHub branch-protection settings; those must be applied and inspected in GitHub.

**Expected output:**

```text
## feat/seat-lock-ttl...origin/feat/seat-lock-ttl
a1b2c3d feat(booking-api): add configurable Redis seat lock TTL
PASS: GitHub governance files present
```

---

## Production Gotchas

Use the symptom to identify which workflow safeguard is missing, then apply the matching rule rather than compensating with a larger or less-reviewed change.

1. **Long-lived `develop` / `release` branches causing painful merge conflicts.**
   - *Symptom:* Teams batch 2 weeks of commits and break `eventflow-prod` on release night because 40 PRs land at once.
   - *Fix:* Stay on trunk-based `main` and hide unfinished checkout features behind an env/feature flag (`ENABLE_WAITLIST=false`).
2. **Stale approvals surviving new force-pushed commits.**
   - *Symptom:* A reviewer approves a 10-line fix; the author pushes a breaking change and merges without re-review.
   - *Fix:* Enable `dismiss_stale_reviews: true` in branch protection so every new commit clears previous approvals.
3. **Mixing formatting rewrites with functional logic.**
   - *Symptom:* A 20-line seat-lock fix appears as a 1,800-line diff; reviewers rubber-stamp real bugs.
   - *Fix:* Land formatting changes in a separate `style:` commit/PR before the `feat:` or `fix:` PR.

## Takeaways

Keep `main` protected, changes small, and branches short-lived. The next page adds local pre-commit checks so common problems are caught before a change is pushed.