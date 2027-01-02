# Phase 07 • Page 7.1 — Inventories & SSH Hardening (`us-east-1`)

> **Goal:** Configure Ansible's agentless push architecture with both static and `aws_ec2` dynamic inventory in `us-east-1`, then harden SSH access on EventFlow bastion and utility hosts using an idempotent role.

## What This Page Covers

An **inventory** tells Ansible which machines it can manage and how to reach them. A static inventory is a hand-maintained list; a dynamic inventory discovers matching EC2 instances from AWS, avoiding stale addresses when instances are replaced. Ansible then connects from its control node to the selected hosts and applies the playbook.

This page moves from local/bootstrap inventory to AWS discovery, then defines and applies the SSH-hardening role. Keep the inventory choice and target group in mind when running the examples: the static inventory and the dynamic inventory use different group names in these examples.

---

## Mental Model / Visual Diagram

The diagram shows two ways to identify hosts, followed by the remote connection and the intended host roles. Inventory discovery does not itself harden a host; the playbook and role perform that configuration after hosts are selected.

```text
Control Node (ansible-playbook)
   ├── Static Inventory (inventories/dev/hosts.ini)   ──┐
   └── Dynamic aws_ec2  (us-east-1 tag:Project=eventflow)┴──▶ SSH / SSM Push (agentless!)
                                                                 │
                                        ┌────────────────────────┴────────────────────────┐
                                        ▼                                                 ▼
                            [bastion-us-east-1a]                               [ops-utility-host]
                             • PermitRootLogin no                               • PasswordAuth no
                             • PubkeyAuth yes                                   • fail2ban + ufw
```

![Ansible Agentless Push Architecture in us-east-1](../../assets/diagrams/phase-07/ansible-push-architecture.svg)

---

## Hands-On Implementation

### 1. Project Layout & `ansible.cfg`

Start by creating the Ansible project directories and setting shared defaults. The configuration selects the dynamic inventory for normal Ansible commands; the later bootstrap and verification examples explicitly select the static inventory instead.

```bash
mkdir -p infra/ansible/{inventories/dev,roles/ssh_hardening/{tasks,handlers,defaults},playbooks,group_vars/all}

cat <<'EOF' > infra/ansible/ansible.cfg
[defaults]
inventory           = inventories/dev/aws_ec2.yml
roles_path          = roles
remote_user         = ubuntu
host_key_checking   = True
retry_files_enabled = False
stdout_callback     = yaml
interpreter_python  = auto_silent

[ssh_connection]
pipelining = True
ssh_args   = -o ControlMaster=auto -o ControlPersist=60s
EOF
```

### 2. Static Inventory (Bootstrap & Local Testing)

Use this explicit host list for bootstrap work and local connection checks. It groups the bastion under `bastion` and its parent `ops`; compare those names with the dynamic inventory groups and the playbook target before applying a play.

```ini
# infra/ansible/inventories/dev/hosts.ini
[bastion]
eventflow-dev-bastion ansible_host=203.0.113.10 ansible_user=ubuntu

[ops:children]
bastion

[all:vars]
aws_region=us-east-1
env_name=dev
```

### 3. Dynamic `aws_ec2` Inventory (`us-east-1` Tag Discovery)

Install the `amazon.aws` collection, then query running EC2 instances by the locked project and environment tags. The `keyed_groups` setting turns each instance's `Role` tag into a group such as `role_bastion`; `compose` sets the connection address to the instance's private IP. This avoids maintaining a list of recycled instance addresses, but the private address still needs a reachable connection path.

```bash
ansible-galaxy collection install amazon.aws

cat <<'EOF' > infra/ansible/inventories/dev/aws_ec2.yml
plugin: amazon.aws.aws_ec2
regions:
  - us-east-1
filters:
  instance-state-name:
    - running
  tag:Project:
    - eventflow
  tag:Environment:
    - dev
keyed_groups:
  - key: tags.Role | default('unassigned')
    prefix: role
    separator: "_"
compose:
  ansible_host: private_ip_address
  aws_region: placement.region
EOF
```

### 4. SSH Hardening Role (`roles/ssh_hardening/`)

The role keeps its tunable defaults separate from its tasks and handler. The task validates the proposed drop-in before installing it, then notifies a handler to validate and reload SSH when the file changes. The forwarding setting is intentionally limited to local forwarding, as explained below.

**`roles/ssh_hardening/defaults/main.yml`:**

```yaml
ssh_port: 22
ssh_allow_users:
  - ubuntu
ssh_max_auth_tries: 3
ssh_login_grace_time: 30
```

**`roles/ssh_hardening/handlers/main.yml`:**

```yaml
- name: Validate and reload sshd
  ansible.builtin.command: sshd -t
  changed_when: false
  notify: Reload ssh service

- name: Reload ssh service
  ansible.builtin.service:
    name: ssh
    state: reloaded
```

**`roles/ssh_hardening/tasks/main.yml`:**

```yaml
- name: Deploy hardened sshd drop-in config
  ansible.builtin.copy:
    dest: /etc/ssh/sshd_config.d/99-eventflow-hardening.conf
    owner: root
    group: root
    mode: "0644"
    validate: "/usr/sbin/sshd -t -f %s"
    content: |
      # Managed by Ansible — EventFlow SSH hardening
      Port {{ ssh_port }}
      PermitRootLogin no
      PasswordAuthentication no
      KbdInteractiveAuthentication no
      PubkeyAuthentication yes
      PermitEmptyPasswords no
      MaxAuthTries {{ ssh_max_auth_tries }}
      LoginGraceTime {{ ssh_login_grace_time }}
      X11Forwarding no
      AllowTcpForwarding local
      ClientAliveInterval 300
      ClientAliveCountMax 2
      AllowUsers {{ ssh_allow_users | join(' ') }}
  notify: Validate and reload sshd

- name: Install and enable fail2ban
  ansible.builtin.apt:
    name: fail2ban
    state: present
    update_cache: true
    cache_valid_time: 3600

- name: Ensure fail2ban service is enabled and running
  ansible.builtin.service:
    name: fail2ban
    enabled: true
    state: started
```

> Note: `AllowTcpForwarding local` stays enabled intentionally so operators can open SSH/SSM local port forwards to RDS (`:5432`) and Redis (`:6379`) when needed, while disabling remote/reverse forwarding.

### 5. Top-Level Playbook (`playbooks/harden.yml`)

This playbook applies the role to the dynamically generated `role_bastion` group and escalates privileges for the host configuration. Ensure the selected inventory contains that group before running it.

```yaml
# infra/ansible/playbooks/harden.yml
- name: Harden EventFlow bastion and utility hosts
  hosts: role_bastion
  become: true
  roles:
    - ssh_hardening
```

---

## Verification Checklist

Run these checks from the Ansible control node. The first checks AWS discovery, the second checks SSH connectivity against the static inventory's `bastion` group, and the third asks the target's SSH daemon for its effective policy. Together they test discovery, access, and the resulting security settings; they do not apply the hardening playbook.

```bash
cd infra/ansible

# 1. Render discovered us-east-1 inventory graph
ansible-inventory -i inventories/dev/aws_ec2.yml --graph

# 2. Confirm ping module succeeds
ansible -i inventories/dev/hosts.ini bastion -m ansible.builtin.ping

# 3. Inspect effective SSH daemon policy on target host
ansible -i inventories/dev/hosts.ini bastion -b -m ansible.builtin.command \
  -a "sshd -T" | grep -E "^(permitrootlogin|passwordauthentication|maxauthtries|pubkeyauthentication)"
```

**Expected output:**

```text
@all:
  |--@role_bastion:
  |  |--ec2-10-0-1-42.compute-1.amazonaws.com
eventflow-dev-bastion | SUCCESS => {
    "ping": "pong"
}
permitrootlogin no
passwordauthentication no
pubkeyauthentication yes
maxauthtries 3
```

---

The graph should contain the discovered bastion, `ping: pong` confirms Ansible can reach the static inventory target, and the final settings show root and password login disabled with public-key authentication enabled. The examples select different inventories, so confirm that both refer to the intended host before treating the checks as one end-to-end verification.

## Production Gotchas

Use these symptoms to diagnose the most consequential risks before changing SSH access:

1. **Locking yourself out after deploying a broken `sshd_config`.**
   - *Symptom:* `ssh` daemon fails to restart after syntax typo and drops all new sessions.
   - *Fix:* Always include `validate: "/usr/sbin/sshd -t -f %s"` on the `copy`/`template` task AND keep an open root/SSM Session Manager window until a second test SSH login succeeds.
2. **Dynamic inventory returning `private_ip_address` when running from outside the VPC.**
   - *Symptom:* `ansible-playbook` times out reaching `10.0.1.x` directly from a laptop.
   - *Fix:* Use **AWS Systems Manager (`community.aws.aws_ssm` connection plugin)** so Ansible tunnels through IAM/SSM without needing any public IP or port 22 open.
3. **Setting `host_key_checking = False` globally.**
   - *Symptom:* Disabling SSH host key verification silently hides man-in-the-middle host swaps.
   - *Fix:* Keep `host_key_checking = True` and pre-seed known hosts via `ssh-keyscan` or prefer SSM sessions (which authenticate via AWS IAM).

## Takeaways

- Inventory selects the hosts; groups and connection settings determine which hosts a play can actually target.
- Validate SSH configuration before reload and retain the stated open root/SSM recovery path until a second login has succeeded.
- Private-IP inventory requires a reachable path, such as the SSM option described above, when the control node is outside the VPC.

