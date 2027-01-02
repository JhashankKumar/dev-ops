# Cloning a Local Git Repository as a Non-Root User

## Scenario

Clone an existing bare Git repository located at `/opt/games.git` into `/usr/src/kodekloudrepos/games` as a standard (non-bare) working copy on the Storage Server (`ststor01`).

### Requirements

- Source repository: `/opt/games.git`
- Target path: `/usr/src/kodekloudrepos/games` (non-bare)
- Executing user and owner: `natasha` (no `sudo` or `root`)
- Do not modify the source repository or existing directory permissions

## Step-by-Step Commands

### 1. Connect to the Storage Server as `natasha`

From the jump host:

```bash
ssh natasha@ststor01
whoami && hostname
```

Expected output confirms user `natasha` on host `ststor01`.

### 2. Inspect Source and Target Directories

Check existing access without changing permissions or ownership:

```bash
cd /usr/src/kodekloudrepos
ls -ld /usr/src/kodekloudrepos /opt/games.git
```

- `/opt/games.git` needs read/execute access for `natasha`.
- `/usr/src/kodekloudrepos` needs write/execute access for `natasha` (directly or via group membership).

### 3. Clone the Repository

Run `git clone` directly as `natasha`:

```bash
git clone /opt/games.git /usr/src/kodekloudrepos/games
```

> **Note:** Because the repository is newly created and unused, Git may print `warning: You appear to have cloned an empty repository.` That is expected and still produces a valid non-bare repository with `origin` configured.

### 4. Verify Ownership, Layout, and Remote

```bash
ls -la /usr/src/kodekloudrepos/games
git -C /usr/src/kodekloudrepos/games remote -v
git -C /usr/src/kodekloudrepos/games rev-parse --is-bare-repository
```

Expected checks:

- `/usr/src/kodekloudrepos/games` and its `.git` directory are owned by `natasha`.
- `origin` points to `/opt/games.git` for both `fetch` and `push`.
- `git rev-parse --is-bare-repository` returns `false`.

## Key Takeaways

- **Avoid `sudo` for `git clone`:** Running `git clone` with `sudo` creates files owned by `root`, which breaks non-root ownership requirements and later Git operations by the application user.
- **Bare vs. non-bare repositories:** A bare repository (commonly ending in `.git`, such as `/opt/games.git`) stores Git objects and refs without a working tree. A standard `git clone` creates a non-bare working copy with metadata inside `.git/`.
- **`git -C <path>`:** Lets you inspect or run Git commands against a repository path without changing your current working directory.