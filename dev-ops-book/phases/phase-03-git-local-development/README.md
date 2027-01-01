# Phase 03: Git Workflows and Local Development

## Outcome

Apply a reviewable Git workflow to the TicketFlow playbook and prepare a safe,
repeatable local repository template. The examples demonstrate branch isolation,
small commits, diff checks, secret exclusion, and pull-request review without
rewriting or changing the history of the parent repository.

## Prerequisites

- Git 2.30 or later
- The Phase 1 service contract and Phase 2 command-line tools
- A GitHub account only if you choose to publish a fork or open a pull request

## Repository template

[`starter-repo/`](starter-repo/) contains reusable Git and editor settings:

- `.gitignore` excludes local credentials, environment files, private keys, build
  outputs, and language caches while explicitly allowing `.env.example`.
- `.gitattributes` standardizes text files to LF and prevents binary assets from being
  treated as mergeable text.
- `.editorconfig` provides consistent indentation and final newlines.
- `.env.example` contains non-secret local endpoint settings only.
- `CONTRIBUTING.md` defines the branch, commit, test, and review loop.
- `.github/pull_request_template.md` prompts for tests, risk, and rollback notes.

Copy these files into a new TicketFlow application repository; do not replace the
parent repository's Git configuration or history.

## Configure identity

Set your real author identity once (or use `--local` in a project repository):

```sh
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
git config --get user.name
git config --get user.email
```

The final two commands must print the values you configured. Do not copy example
identity values into a real commit.

## Feature-branch loop

From a clean clone of the application repository:

```sh
git switch main
git pull --ff-only
git switch -c feat/booking-idempotency
# make a small, focused change
git status --short
git diff --check
git diff
git add path/to/changed-file
git diff --cached --check
git diff --cached
git commit -m "feat(booking): make booking requests idempotent"
git push -u origin feat/booking-idempotency
```

Open a pull request, wait for required checks and review, then use the repository's
approved merge method. Never force-push a shared branch or commit directly to
`main`. If a rebase is required, coordinate first and use `--force-with-lease`, not
`--force`.

## Verify secret hygiene

Run from the playbook repository root:

```sh
git -C dev-ops-book/phases/phase-03-git-local-development/starter-repo \
  check-ignore --no-index -v .env
git -C dev-ops-book/phases/phase-03-git-local-development/starter-repo \
  check-ignore --no-index .env.example
```

The first command must report the starter `.gitignore` rule that excludes `.env`.
The second command must exit `1` with no output: the example file is intentionally
trackable. Never use real credentials in `.env.example`.

## Local development conventions

- Keep service-specific configuration in environment variables; keep shared defaults
  non-secret and documented.
- Do not commit `.env`, private keys, Terraform state, kubeconfigs, or cloud
  credentials.
- Keep each change small enough to review; include the command and result for each
  relevant test in the pull request.
- Use the Phase 1 service names and ports; update the catalog if an intentional
  contract change is reviewed.
- Resolve merge conflicts explicitly, then rerun the affected tests.

## Verification

From the playbook repository root:

```sh
git -C dev-ops-book/phases/phase-03-git-local-development/starter-repo \
  check-ignore --no-index -v .env
git -C dev-ops-book/phases/phase-03-git-local-development/starter-repo \
  check-ignore --no-index .env.example
git diff --check
```

Expected: `.env` is ignored, `.env.example` remains trackable, and `git diff --check`
reports no whitespace errors. A nonzero exit from the second `check-ignore` is the
expected result.

## Cleanup

No repository clone, commit, branch, credential, or cloud resource is created by
reading this phase. If practicing in a new repository, remove only that disposable
clone after confirming it contains no work you need.
