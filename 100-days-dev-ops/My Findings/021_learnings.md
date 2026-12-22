# Bare Git Repository Setup on Storage Server (`ststor01`)

This guide covers installing Git and initializing a central bare Git repository on the Storage Server (`ststor01`) in Stratos DC.

## Requirements

* **Host:** `ststor01` (Storage Server)
* **User:** `natasha` (with `sudo`)
* **Package:** Install `git` via `yum`
* **Repository Path:** `/opt/cluster.git` (bare repository; owner can be `root` or `natasha`)

## Step-by-Step Commands

### 1. Connect to the Storage Server (`ststor01`)

```bash
ssh natasha@ststor01
hostname
```

### 2. Install Git via `yum`

```bash
sudo yum install -y git
git --version
```

### 3. Initialize the Bare Repository at `/opt/cluster.git`

```bash
sudo git init --bare /opt/cluster.git
```

*(Optional: Run `sudo chown -R natasha:natasha /opt/cluster.git` if `natasha` needs direct write access without `sudo`.)*

### 4. Verify the Bare Repository

```bash
ls -la /opt/cluster.git
git --git-dir=/opt/cluster.git rev-parse --is-bare-repository
```

*Expected checks:*
* Directory contains `HEAD`, `config`, `objects/`, and `refs/` directly inside `/opt/cluster.git` (no working tree).
* `rev-parse --is-bare-repository` returns `true`.

## Key Takeaways

* **Bare vs. Non-Bare Repositories:** A bare repository (`git init --bare`) stores only Git history, refs, and objects directly in the target directory without a checked-out working directory. This prevents push conflicts and makes it ideal as a shared central remote repository for development teams.
* **Inspecting Bare Repositories:** Use `--git-dir=/opt/cluster.git` (or `git -C /opt/cluster.git`) to run Git inspection commands directly against a bare repository path.