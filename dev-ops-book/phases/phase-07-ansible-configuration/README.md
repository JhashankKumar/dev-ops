# Phase 07: Configuration Management with Ansible

## Outcome

Use an idempotent Ansible role to maintain time synchronization and optional SSM
agent service state on a designated Linux operations host. EKS worker nodes are
managed by EKS and Kubernetes; do not configure them with Ansible.

## Prerequisites

- Python 3.11+
- Ansible Core 2.18.6 (pinned in `requirements.txt`)
- A disposable or explicitly approved Debian/Ubuntu, RHEL, or Amazon Linux host
- Privilege escalation only on the designated target

## Install the pinned controller dependency

From this directory:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --requirement requirements.txt
ansible --version
```

The virtual environment is ignored by Git. Do not install Ansible into a shared
system Python environment.

## Review the inventory and role

The checked-in inventory targets only `127.0.0.1` for a disposable lab. Replace it
with an approved inventory source when managing another host; never commit private
addresses, SSH keys, passwords, or AWS credentials. Use the organization's approved
SSM or private management path; do not open public SSH for this playbook.

`roles/linux_baseline`:

- Fails early on unsupported OS families.
- Installs the distribution's `chrony` package only when missing.
- Enables and starts the matching time service.
- Optionally ensures the preinstalled Amazon SSM Agent is running on Amazon Linux.
- Uses Ansible modules and state declarations rather than shell commands.

Set `ticketflow_manage_ssm_agent=true` only when the target is an Amazon Linux SSM
managed host. The baseline intentionally does not patch every package, edit SSH,
change firewall policy, or touch EKS nodes.

## Syntax and dry-run verification

```sh
ansible-playbook --syntax-check playbooks/linux-baseline.yml
ansible-inventory --list
ansible-playbook --check --diff --ask-become-pass playbooks/linux-baseline.yml
```

Expected: syntax check succeeds, inventory lists only the configured lab host, and
check mode reports proposed changes without applying them. Check-mode output can
vary with OS packages and current service state. Never run the non-check playbook on
a workstation or production host without an approved change window.

## Apply and verify idempotence on a disposable target

Only after reviewing the diff and obtaining authorization:

```sh
ansible-playbook --diff --ask-become-pass playbooks/linux-baseline.yml
ansible-playbook --diff --ask-become-pass playbooks/linux-baseline.yml
```

The second run should report `changed=0` for an already converged host. If it reports
changes repeatedly, fix the task rather than accepting a non-idempotent role.

## Verification

Run syntax check and inventory inspection from this directory. They do not require
root privileges or make changes. Package/service convergence must be tested on a
disposable VM matching the target OS; the playbook is intentionally not applied to
the current workstation during this guide's validation.

## Safety and cleanup

- Keep credentials in the organization's secret manager or protected Ansible Vault
  files; never put them in inventory or `group_vars`.
- Preserve host-key checking and use short-lived operator credentials.
- Do not use `shell` or `command` for configuration that has an Ansible module.
- Remove the local environment when finished with `deactivate` and `rm -rf .venv`
  only after checking `pwd` and confirming this is the Phase 7 directory.
