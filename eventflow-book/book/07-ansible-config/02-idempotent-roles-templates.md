# Phase 07 • Page 7.2 — Idempotent Roles, Jinja2 Templates & Handlers

> **Goal:** Build reusable, idempotent Ansible roles using Jinja2 templates, handlers, and strict `changed_when` rules so running a playbook twice reports `changed=0` every time.

## What Idempotence Means Here

An idempotent playbook can be applied repeatedly: the first run may bring a host into the desired state, while a later run makes no further changes. A `changed=0` second run is useful because it distinguishes real drift from routine reapplication. Ansible modules such as `template` and `file` compare the requested state with the current state; a raw command needs an explicit rule for whether it changed anything.

This page builds one role from defaults, a template, tasks, and a handler, then checks its behavior on consecutive runs.

---

## Mental Model / Visual Diagram

Defaults provide caller-overridable baseline values, templates render those values into host files, and tasks apply the desired state. A handler is deferred work: it runs once at the end of the play when a notifying task reports a change.

```text
roles/eventflow_env/
├── defaults/main.yml     (lowest precedence: safe baseline values)
├── vars/main.yml         (role-internal constants)
├── templates/*.j2        (Jinja2 renders host/env-specific config files)
├── tasks/main.yml        (declarative modules + explicit changed_when)
└── handlers/main.yml     (triggered ONLY when notified tasks actually change!)
          │
          ▼
   Run 1: changed=3  ──▶  Run 2: changed=0, failed=0  (TRUE IDEMPOTENCY!)
```

---

## Hands-On Implementation

### 1. Create the `eventflow_env` Role Structure

Create the conventional role directories first so Ansible can locate its defaults, tasks, template, and handler in their expected places.

```bash
mkdir -p infra/ansible/roles/eventflow_env/{defaults,tasks,templates,handlers}
```

### 2. Define Role Defaults (`defaults/main.yml`)

These defaults encode the EventFlow environment and service contract. A caller can override defaults when applying the role to another environment; the values here remain the safe baseline.

```yaml
# infra/ansible/roles/eventflow_env/defaults/main.yml
eventflow_env_name: dev
eventflow_aws_region: us-east-1
eventflow_pg_host: "eventflow-dev-pg.example.us-east-1.rds.amazonaws.com"
eventflow_pg_port: 5432
eventflow_redis_host: "eventflow-dev-redis.example.use1.cache.amazonaws.com"
eventflow_redis_port: 6379
eventflow_services:
  - name: web
    port: 3000
    health_path: /healthz
  - name: booking-api
    port: 4000
    health_path: /api/readyz
  - name: ticket-worker
    port: 5000
    health_path: /healthz
```

### 3. Author a Jinja2 Template (`templates/eventflow-ops.env.j2`)

Jinja2 is the template language Ansible uses to insert variables and repeat a block for each service. This template separates the environment-specific values from the file layout, while the service loop renders a port and health path for each declared service.

```jinja2
# Managed by Ansible — DO NOT EDIT MANUALLY
# Environment: {{ eventflow_env_name }} | Region: {{ eventflow_aws_region }}
PROJECT=eventflow
ENV={{ eventflow_env_name }}
AWS_DEFAULT_REGION={{ eventflow_aws_region }}
PGHOST={{ eventflow_pg_host }}
PGPORT={{ eventflow_pg_port }}
PGDATABASE=eventflow
PGSSLMODE=require
REDIS_HOST={{ eventflow_redis_host }}
REDIS_PORT={{ eventflow_redis_port }}
REDIS_TLS=true

{% for svc in eventflow_services %}
SERVICE_{{ svc.name | upper | replace('-', '_') }}_PORT={{ svc.port }}
SERVICE_{{ svc.name | upper | replace('-', '_') }}_HEALTH={{ svc.health_path }}
{% endfor %}
```

### 4. Tasks with Proper Idempotency (`tasks/main.yml`)

The tasks create the directory, render the file, and install the region helper with state-aware modules. The journal probe is a read-only command: `changed_when: false` prevents it from claiming a change, while `check_mode: false` lets the probe run even during check mode. The following assertion makes an inactive journal an explicit failure instead of silently accepting it.

```yaml
# infra/ansible/roles/eventflow_env/tasks/main.yml
- name: Ensure EventFlow ops config directory exists
  ansible.builtin.file:
    path: /etc/eventflow
    state: directory
    owner: root
    group: ubuntu
    mode: "0750"

- name: Render EventFlow environment contract file
  ansible.builtin.template:
    src: eventflow-ops.env.j2
    dest: /etc/eventflow/ops.env
    owner: root
    group: ubuntu
    mode: "0640"
  notify: Emit EventFlow config reload log

- name: Set AWS default region profile helper in /etc/profile.d
  ansible.builtin.copy:
    dest: /etc/profile.d/eventflow-region.sh
    owner: root
    group: root
    mode: "0644"
    content: |
      export AWS_DEFAULT_REGION="{{ eventflow_aws_region }}"
      export EVENTFLOW_ENV="{{ eventflow_env_name }}"

- name: Check local systemd journal availability (read-only command)
  ansible.builtin.command: systemctl is-active systemd-journald
  register: journal_status
  changed_when: false
  check_mode: false

- name: Assert journald is active
  ansible.builtin.assert:
    that:
      - journal_status.stdout == "active"
    fail_msg: "systemd-journald must be active for EventFlow host audit logs"
```

### 5. Handler (`handlers/main.yml`)

The template task notifies this handler only when its rendered file changes. The handler logs that update without reporting a host change; it does not reload a service.

```yaml
# infra/ansible/roles/eventflow_env/handlers/main.yml
- name: Emit EventFlow config reload log
  ansible.builtin.command: >
    logger -t eventflow-ansible "Updated /etc/eventflow/ops.env for {{ eventflow_env_name }}"
  changed_when: false
```

### 6. Consume the Role in a Playbook

The playbook selects the bastion group, enables privilege escalation, and applies the role. This gives the role a concrete host context without embedding host selection into the role itself.

```yaml
# infra/ansible/playbooks/configure-ops.yml
- name: Apply EventFlow ops configuration
  hosts: role_bastion
  become: true
  roles:
    - eventflow_env
```

---

## Verification Checklist

Run the playbook twice in succession. The first run may create or update files; the second run should find the requested state already present and report no changes. This tests idempotence on the selected host, not merely whether the YAML parses.

```bash
cd infra/ansible

# First run: creates /etc/eventflow/ops.env and profile script
ansible-playbook -i inventories/dev/hosts.ini playbooks/configure-ops.yml

# Second run: must be completely idempotent (changed=0, failed=0)
ansible-playbook -i inventories/dev/hosts.ini playbooks/configure-ops.yml
```

**Expected output (second run):**

```text
PLAY RECAP *********************************************************************
eventflow-dev-bastion      : ok=5    changed=0    unreachable=0    failed=0    skipped=0
```

---

`changed=0` means no task altered the host on the second pass; `failed=0` means all tasks, including the journald assertion, completed successfully.

## Production Gotchas

When a run does not converge as expected, use these symptoms to narrow the cause:

1. **Using `shell`/`command` tasks without `changed_when` or `creates`.**
   - *Symptom:* Every playbook run reports `changed=4` even when the host is already configured, masking real drift and triggering unnecessary service restarts via handlers.
   - *Fix:* Prefer native declarative modules (`copy`, `template`, `lineinfile`, `package`, `service`). When `command` is unavoidable, set `changed_when: false` for read-only checks or `creates:` for one-time file generation.
2. **Handlers never running after a mid-play failure.**
   - *Symptom:* Config file is updated on disk, a later task fails, so the handler never reloads the service — leaving disk and memory out of sync.
   - *Fix:* Call `ansible.builtin.meta: flush_handlers` immediately after critical config+service pairs if downstream tasks depend on the reloaded daemon.
3. **Hardcoding `vars/main.yml` values that callers try to override.**
   - *Symptom:* Passing `-e eventflow_env_name=prod` fails to override role variables because `vars/main.yml` outranks inventory/group vars.
   - *Fix:* Put user-overridable parameters in `defaults/main.yml` (lowest precedence) and reserve `vars/main.yml` for internal constants only.

## Takeaways

- Put caller-overridable values in role defaults and host-specific rendering in templates.
- Use state-aware Ansible modules where possible; explicitly mark read-only commands as unchanged.
- A clean second run is the practical check that the role has converged.
