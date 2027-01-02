# Phase 03 • Page 3.2 — Pre-Commit Hooks & Gitleaks Secret Scanning

> **Goal:** Automatically stop leaked credentials, syntax errors, and malformed YAML/JSON on your laptop before a single commit leaves your machine.

## Why Run Checks Before a Commit?

A pre-commit hook is a local check that runs as part of `git commit`. It can reject a commit when a configured check fails, giving the author a chance to fix the issue before the change enters shared history. These checks complement—not replace—review and CI.

The tools below cover different risks: credential exposure, shell mistakes, invalid configuration, and unsafe files. The diagram shows the intended outcome: any failing check aborts the commit; a passing set allows it to be recorded.

---

## Mental Model / Visual Diagram

```text
git commit ──▶ pre-commit runner ──┬── gitleaks (secret scan) ──┬── FAIL: commit aborted
                                   ├── shellcheck / yamllint  ──┤
                                   └── whitespace / large-file──┴── PASS: commit recorded
```

| Check | Tool | Prevents |
| --- | --- | --- |
| Secret detection | `gitleaks` | Hard-coded cloud keys, PATs, DB URLs, private keys |
| Shell safety | `shellcheck` | Unquoted vars, masked `local x=$(...)` bugs |
| Config hygiene | `check-yaml`, `check-json` | Broken K8s manifests or Compose files |
| File safety | `check-added-large-files` | Accidental build tarballs or `.pcap` files in Git |

---

## Hands-On Implementation

Create the configuration in the EventFlow repository, then install and run the selected tools. The configuration pins each hook repository to a revision so contributors use the versions recorded here.

### 1. Create `eventflow/.pre-commit-config.yaml`

This file selects whitespace, YAML/JSON, merge-conflict, large-file, private-key, Gitleaks, and ShellCheck checks. The arguments shown configure the YAML hook to accept multiple documents, cap added files at 512 KB, and report ShellCheck warnings.

```bash
cat <<'EOF' > eventflow/.pre-commit-config.yaml
repos:
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v5.0.0
    hooks:
      - id: trailing-whitespace
      - id: end-of-file-fixer
      - id: check-yaml
        args: [--allow-multiple-documents]
      - id: check-json
      - id: check-merge-conflict
      - id: check-added-large-files
        args: [--maxkb=512]
      - id: detect-private-key

  - repo: https://github.com/gitleaks/gitleaks
    rev: v8.21.2
    hooks:
      - id: gitleaks
        name: gitleaks (staged secret scan)

  - repo: https://github.com/shellcheck-py/shellcheck-py
    rev: v0.10.0.1
    hooks:
      - id: shellcheck
        args: [-S, warning]
EOF
```

### 2. Add Custom Gitleaks Rules (`eventflow/.gitleaks.toml`)

The custom rule detects PostgreSQL DSNs with a password that is not one of the listed placeholders. The allowlist excludes the documented example paths from scanning; keep it narrow so it does not hide real credentials elsewhere.

```bash
cat <<'EOF' > eventflow/.gitleaks.toml
title = "EventFlow Gitleaks Configuration"

[extend]
useDefault = true

[[rules]]
id = "eventflow-postgres-dsn-password"
description = "Hard-coded PostgreSQL DSN with non-placeholder password"
regex = '''postgres(?:ql)?://[^:\s]+:(?!CHANGE_ME|eventflow_local|\$\{)[^@\s]+@'''
tags = ["secret", "database", "eventflow"]

[allowlist]
description = "Allow documentation examples and local env templates"
paths = [
  '''\.env\.example$''',
  '''eventflow-book/''',
]
EOF
```

### 3. Install & Run Across the Repo

Install the tools for the operating system you use, then install the repository hook and run all configured checks across the repository. The commands below show Homebrew for macOS and identify pipx/apt plus the Gitleaks release as Ubuntu options.

```bash
# Install tooling (macOS Homebrew shown; on Ubuntu use pipx/apt + gitleaks release)
brew install pre-commit gitleaks shellcheck

cd eventflow
pre-commit install
pre-commit run --all-files
gitleaks detect --source . --config .gitleaks.toml --verbose
```

---

## Verification Checklist

Run the version and hook commands from the EventFlow repository. A passing result means the configured checks completed without reporting a problem for the files they inspected; it is not proof that every possible secret or defect has been found.

```bash
cd eventflow
gitleaks version
pre-commit run --all-files
```

**Expected output:**

```text
8.21.2
trim trailing whitespace.................................................Passed
fix end of files.........................................................Passed
check yaml...............................................................Passed
check json...............................................................Passed
check for merge conflicts................................................Passed
check for added large files..............................................Passed
detect private key.......................................................Passed
gitleaks (staged secret scan)............................................Passed
shellcheck...............................................................Passed
```

---

## Production Gotchas

When a check reports a problem, determine whether it is a real exposure or a reviewed synthetic example before changing the configuration. The actions below preserve scanning rather than disabling it to get a commit through.

1. **Treating a leaked secret as "fixed" after deleting it in the next commit.**
   - *Symptom:* Someone removes a key in commit `b2`, but commit `a1` still lives in Git history, forks, and CI caches.
   - *Fix:* **Rotate/revoke the credential immediately** as step 1. Only rewrite Git history (`git filter-repo`) after rotation.
2. **Skipping hooks habitually with `git commit --no-verify`.**
   - *Symptom:* Local protection becomes theater and bad YAML/secrets land on `main`.
   - *Fix:* Mirror the exact same `gitleaks` and `shellcheck` checks as **required GitHub Actions CI checks** (Phase 10).
3. **False positives in `.env.example` causing devs to disable Gitleaks globally.**
   - *Symptom:* Developers turn off secret scanning because placeholder values trigger alerts.
   - *Fix:* Narrow allowlists strictly to `.env.example` or add inline `# gitleaks:allow` comments on reviewed synthetic test strings.

## Takeaways

Local hooks provide an early feedback loop, while the same important checks should also run in CI. Next, provision the local database and queue services that the application will use.