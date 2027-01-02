# Git Revert Workflow — Learnings & Command Reference

This guide covers safely reverting the latest commit (`HEAD`) in a shared Git repository with a custom commit message on `ststor01`.

## Requirements

* **Host:** `ststor01` (Storage Server)
* **User:** `natasha` (using `sudo` for `root`-owned repository files)
* **Repository Path:** `/usr/src/kodekloudrepos/official`
* **Action:** Revert `HEAD` (`add data.txt file`) back to the state of `initial commit`
* **Commit Message:** `revert official` (all lowercase)

## Step-by-Step Commands

### 1. Navigate to the Repository Directory

```bash
ssh natasha@ststor01
cd /usr/src/kodekloudrepos/official
sudo git log --oneline -n 5
```

### 2. Revert `HEAD` and Set the Custom Commit Message

Using `--no-commit` (`-n`) stages the inverse changes without opening an interactive text editor, allowing you to pass the exact commit message with `-m`:

```bash
sudo git revert --no-commit HEAD
sudo git commit -m "revert official"
```

*(If Git prompts for user identity on a `root`-owned repo, set it locally first:)*

```bash
sudo git config user.name "natasha"
sudo git config user.email "natasha@stratos.dc"
sudo git commit -m "revert official"
```

### 3. Verify the Commit Log and Working Tree

```bash
sudo git log --oneline -n 3
sudo git status
ls -la /usr/src/kodekloudrepos/official
```

*Expected checks:*
* `HEAD` shows the commit message `revert official`.
* `data.txt` is removed and the working directory matches `initial commit`.
* `git status` outputs `nothing to commit, working tree clean`.

## Key Takeaways

* **`git revert` vs. `git reset`:** `git revert` creates a new commit that undoes the changes from a previous commit without rewriting commit history, making it safe for shared repositories where history must remain intact.
* **Custom Revert Messages (`--no-commit`):** By default, `git revert HEAD` opens an editor with `Revert "<original message>"`. Pairing `git revert --no-commit HEAD` with `git commit -m "<message>"` gives exact control over the commit message in non-interactive shells.
* **Working Directory Context:** Running Git commands from `/home/natasha` produces `fatal: not a git repository`. Always `cd` into `/usr/src/kodekloudrepos/official` (or pass `git -C /usr/src/kodekloudrepos/official`) before executing Git operations.