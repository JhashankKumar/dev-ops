# Git Remotes & Push Workflow — Learnings & Command Reference

This guide covers adding a secondary Git remote (`dev_apps`), committing a new file to the `master` branch, and pushing updates to the new remote repository on `ststor01`.

## Requirements

* **Host:** `ststor01` (Storage Server)
* **Local Repository Path:** `/usr/src/kodekloudrepos/apps`
* **New Remote:** Name `dev_apps` pointing to `/opt/xfusioncorp_apps.git`
* **File Change:** Copy `/tmp/index.html` into `/usr/src/kodekloudrepos/apps/` and commit to `master`
* **Push Target:** Push the `master` branch to the `dev_apps` remote

## Step-by-Step Commands

### 1. Navigate to the Local Git Repository

```bash
ssh natasha@ststor01
cd /usr/src/kodekloudrepos/apps
git remote -v
```

### 2. Add the New Remote (`dev_apps`)

```bash
sudo git remote add dev_apps /opt/xfusioncorp_apps.git
git remote -v
```

### 3. Copy, Stage, and Commit `/tmp/index.html` on `master`

```bash
sudo cp /tmp/index.html /usr/src/kodekloudrepos/apps/index.html
sudo git checkout master
sudo git add index.html
sudo git commit -m "Add index.html"
```

### 4. Push `master` to the `dev_apps` Remote

```bash
sudo git push dev_apps master
```

### 5. Verify Remote Refs and Status

```bash
git status
git ls-remote dev_apps
```

## Key Takeaways

* **Always Run Git Commands Inside the Repository Directory:** Running `git remote add` from `/home/natasha` triggers `fatal: not a git repository (or any of the parent directories): .git`. Always `cd` into `/usr/src/kodekloudrepos/apps` (or pass `-C /usr/src/kodekloudrepos/apps`) before running repository commands.
* **Managing Multiple Remotes:** A single local Git repository can track multiple remotes simultaneously (e.g., `origin` pointing to `/opt/apps.git` and `dev_apps` pointing to `/opt/xfusioncorp_apps.git`). Use `git remote -v` to confirm both `fetch` and `push` URLs.
* **Explicit Push Targets (`git push <remote> <branch>`):** When pushing to a newly added remote rather than `origin`, explicitly specify both the remote name and branch (`git push dev_apps master`) to ensure commits land in the intended repository.