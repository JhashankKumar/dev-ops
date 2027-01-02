# Phase 07 • Page 7.3 — Bastion & EventFlow Diagnostic Tooling

> **Goal:** Provision EventFlow's bastion/operations host with pinned CLI diagnostics (`psql`, `redis-cli`, `kubectl`, `helm`, `curl`, `jq`, `tcpdump`) and AWS SSM Session Manager access so engineers can debug private services without exposing RDS or Redis to the internet.

## Before You Begin

This page composes the `ssh_hardening` and `eventflow_env` roles from the preceding notes with a new tools role. The examples target `role_bastion` and use AWS Systems Manager for operator access; SSM still depends on the instance profile and network access described below.

---

## Mental Model / Visual Diagram

The bastion is an operator-controlled hop into private services: engineers authenticate to AWS and start an SSM session, then use diagnostic clients from the bastion. The database and cache remain private targets rather than becoming internet-facing services.

```text
Operator Laptop ──[AWS SSM Session / IAM Auth]──▶ [EventFlow Bastion (zero public port 22!)]
                                                        ├── psql       ──▶ RDS PostgreSQL 16 (:5432 TLS)
                                                        ├── redis-cli  ──▶ ElastiCache Redis 7 (:6379 TLS)
                                                        ├── kubectl/helm ▶ EKS Cluster (eventflow-dev/staging/prod)
                                                        └── curl/jq/tcpdump ▶ Internal health & packet triage
```

---

## Hands-On Implementation

### 1. Create the `bastion_tools` Role

Create the role directories, then declare the pinned Kubernetes and Helm versions and the APT packages the tasks install.

```bash
mkdir -p infra/ansible/roles/bastion_tools/{defaults,tasks}
```

**`roles/bastion_tools/defaults/main.yml`:**

```yaml
kubectl_version: "1.31.4"
helm_version: "3.16.4"
bastion_apt_packages:
  - postgresql-client-16
  - redis-tools
  - curl
  - jq
  - tcpdump
  - dnsutils
  - netcat-openbsd
  - ca-certificates
  - gnupg
  - unzip
```

**`roles/bastion_tools/tasks/main.yml`:**

The task sequence adds the PostgreSQL package source before installing the matching client, then checks existing CLI versions before replacing them. The version probes are read-only and tolerate a missing binary; the final SSM service task ensures the agent is started and enabled but deliberately does not fail the play if that service name is unavailable.

```yaml
- name: Add PostgreSQL official APT key ring
  ansible.builtin.get_url:
    url: https://www.postgresql.org/media/keys/ACCC4CF8.asc
    dest: /etc/apt/keyrings/postgresql.asc
    mode: "0644"

- name: Configure PostgreSQL 16 APT repository
  ansible.builtin.apt_repository:
    repo: "deb [signed-by=/etc/apt/keyrings/postgresql.asc] https://apt.postgresql.org/pub/repos/apt {{ ansible_distribution_release }}-pgdg main"
    filename: pgdg
    state: present

- name: Install diagnostic packages (psql, redis-cli, curl, jq, tcpdump)
  ansible.builtin.apt:
    name: "{{ bastion_apt_packages }}"
    state: present
    update_cache: true
    cache_valid_time: 3600

- name: Check installed kubectl version
  ansible.builtin.command: kubectl version --client -o json
  register: kubectl_current
  changed_when: false
  failed_when: false
  check_mode: false

- name: Download and install pinned kubectl binary
  ansible.builtin.get_url:
    url: "https://dl.k8s.io/release/v{{ kubectl_version }}/bin/linux/amd64/kubectl"
    dest: /usr/local/bin/kubectl
    mode: "0755"
  when: kubectl_current.rc != 0 or (kubectl_version not in (kubectl_current.stdout | default('')))

- name: Check installed helm version
  ansible.builtin.command: helm version --short
  register: helm_current
  changed_when: false
  failed_when: false
  check_mode: false

- name: Download Helm tarball
  ansible.builtin.get_url:
    url: "https://get.helm.sh/helm-v{{ helm_version }}-linux-amd64.tar.gz"
    dest: "/tmp/helm-v{{ helm_version }}.tar.gz"
    mode: "0644"
  when: helm_current.rc != 0 or (helm_version not in (helm_current.stdout | default('')))

- name: Extract Helm binary to /usr/local/bin
  ansible.builtin.unarchive:
    src: "/tmp/helm-v{{ helm_version }}.tar.gz"
    dest: /usr/local/bin
    remote_src: true
    extra_opts:
      - "--strip-components=1"
      - "linux-amd64/helm"
    mode: "0755"
  when: helm_current.rc != 0 or (helm_version not in (helm_current.stdout | default('')))

- name: Verify amazon-ssm-agent is running (zero-port-22 remote access)
  ansible.builtin.systemd:
    name: snap.amazon-ssm-agent.amazon-ssm-agent.service
    state: started
    enabled: true
  failed_when: false
```

### 2. Why AWS SSM Session Manager Beats Open Port 22

For this access path, attach the managed IAM policy `AmazonSSMManagedInstanceCore` to the bastion instance profile instead of opening TCP `:22` to your office IP on `sg-bastion`. The first command starts an interactive session; the second forwards a local port to the private PostgreSQL endpoint. Use the shown region, target, and port values as written.

```bash
# Connect interactively with zero open inbound ports & full CloudTrail audit trail
aws ssm start-session --region us-east-1 --target i-0123456789abcdef0

# Or tunnel private RDS PostgreSQL 16 (:5432) cleanly to localhost:15432
aws ssm start-session --region us-east-1 \
  --target i-0123456789abcdef0 \
  --document-name AWS-StartPortForwardingSessionToRemoteHost \
  --parameters '{"host":["eventflow-dev-pg.example.us-east-1.rds.amazonaws.com"],"portNumber":["5432"],"localPortNumber":["15432"]}'
```

### 3. Add Role to Playbook

Compose the hardening, environment, and tooling roles in one play targeting the bastion group. This makes the diagnostic host configuration a single repeatable playbook operation.

```yaml
# infra/ansible/playbooks/bastion.yml
- name: Configure EventFlow bastion and ops diagnostics
  hosts: role_bastion
  become: true
  roles:
    - ssh_hardening
    - eventflow_env
    - bastion_tools
```

---

## Verification Checklist

Run the playbook, then execute the checks on the static inventory's `bastion` group. The output confirms the named diagnostic clients are installed and runnable; it does not test a live database, Redis, or EKS connection.

```bash
cd infra/ansible
ansible-playbook -i inventories/dev/hosts.ini playbooks/bastion.yml

ansible -i inventories/dev/hosts.ini bastion -m ansible.builtin.shell -a '
  echo "psql: $(psql --version)"
  echo "redis-cli: $(redis-cli --version)"
  echo "kubectl: $(kubectl version --client --short 2>/dev/null || kubectl version --client -o json | jq -r .clientVersion.gitVersion)"
  echo "helm: $(helm version --short)"
  echo "jq: $(jq --version)"
  echo "tcpdump: $(tcpdump --version 2>&1 | head -n1)"
'
```

**Expected output:**

```text
psql: psql (PostgreSQL) 16.x
redis-cli: redis-cli 7.x
kubectl: v1.31.4
helm: v3.16.4+...
jq: jq-1.7
tcpdump: tcpdump version 4.99.x
```

---

The major-version prefixes should match the pinned client contracts shown here; the `+...` on Helm indicates build metadata after its version. A version check proves the local tool is available, not that its credentials or network path to a service are working.

## Production Gotchas

If a tool works on the host but service diagnosis is still blocked, check these common causes:

1. **Ubuntu default repo installs PostgreSQL 14 `psql` client instead of 16.**
   - *Symptom:* Running `pg_dump` against EventFlow's RDS PostgreSQL 16 fails with `server version: 16.4; pg_dump version: 14.x — aborting because of server version mismatch`.
   - *Fix:* Add the official PGDG repository (included above) so `psql` and `pg_dump` match PostgreSQL **16**.
2. **Installing `kubectl` without pinning the version.**
   - *Symptom:* Unpinned latest `kubectl` drifts more than ±1 minor version from EKS `1.31`, causing subtle API schema errors.
   - *Fix:* Pin `kubectl_version: "1.31.4"` in `defaults/main.yml` and bump it alongside Terraform's `kubernetes_version` variable.
3. **Leaving raw packet captures (`tcpdump -w`) on the bastion root disk.**
   - *Symptom:* `/var` fills to 100% and crashes `ssm-agent`, locking operators out during an active incident.
   - *Fix:* Always bound captures with `-c 500` (packet count) or `-G 60 -W 2` (rotating files) and delete `.pcap` files immediately after triage.

## Takeaways

- Pin diagnostic clients to versions compatible with the EventFlow platform contract.
- Use SSM for operator access and keep RDS and Redis private.
- Bound and remove packet captures so diagnostic work does not consume the bastion's root disk.
