# Phase 07 • Page 7.5 — Verification, `--check --diff`, Lint & Molecule

> **Goal:** Validate every EventFlow Ansible playbook before touching AWS hosts using syntax checks, dry-run `--check --diff`, `ansible-lint`, and a minimal Molecule Docker test suite.

## Why Use Multiple Gates?

Each gate catches a different class of problem before a real apply: syntax checking catches playbook parsing and module-parameter issues; lint checks style and common Ansible mistakes; Molecule exercises a role in a disposable container and includes an idempotence pass; check mode previews proposed changes against a selected host. Passing one gate does not replace the others.

The order in the diagram keeps local/static checks and the container test ahead of the real-host preview and apply.

---

## Mental Model / Visual Diagram

Treat the flow as a promotion path: validate the files, exercise the role locally, inspect what a target-host run would change, and only then perform a real apply.

```text
Code Change ──▶ [1] --syntax-check ──▶ [2] ansible-lint ──▶ [3] Molecule (Docker container)
                                                                       │
                                                                       ▼ (passes idempotence!)
                                                            [4] --check --diff (dry-run vs host)
                                                                       │
                                                                       ▼ (approved!)
                                                            [5] ansible-playbook (real apply)
```

---

## Hands-On Implementation

### 1. Gate 1 & Gate 2: Syntax Check + `ansible-lint`

Install the shown local validation tools, then change into the Ansible project so its inventory and paths resolve as shown. The syntax check validates the playbook structure; lint evaluates the playbooks and roles against Ansible conventions and the project profile.

```bash
pip install --user ansible-lint molecule molecule-plugins[docker]

cd infra/ansible

# Gate 1: Fast YAML + module parameter syntax validation
ansible-playbook --syntax-check playbooks/bastion.yml \
  -i inventories/dev/hosts.ini

# Gate 2: Static analysis with ansible-lint
ansible-lint playbooks/ roles/
```

Add `.ansible-lint` at `infra/ansible/.ansible-lint` to codify project rules:

```yaml
# infra/ansible/.ansible-lint
profile: moderate
exclude_paths:
  - .cache/
  - group_vars/dev/vault.yml
warn_list:
  - experimental
```

### 2. Gate 3: Minimal Molecule Config for Role Testing (Local Docker)

Molecule runs the `eventflow_env` role in a disposable local Docker container, rather than applying it to an AWS host. The configuration below names the image and container settings, then points Molecule to the converge and verify playbooks. The assertions check the rendered region and service/datastore port contract.

```bash
mkdir -p infra/ansible/roles/eventflow_env/molecule/default

cat <<'EOF' > infra/ansible/roles/eventflow_env/molecule/default/molecule.yml
dependency:
  name: galaxy
driver:
  name: docker
platforms:
  - name: eventflow-test-ubuntu
    image: geerlingguy/docker-ubuntu2204-ansible:latest
    pre_build_image: true
    privileged: true
    command: ""
    volumes:
      - /sys/fs/cgroup:/sys/fs/cgroup:rw
    cgroupns_mode: host
provisioner:
  name: ansible
  playbooks:
    converge: converge.yml
    verify: verify.yml
verifier:
  name: ansible
EOF

cat <<'EOF' > infra/ansible/roles/eventflow_env/molecule/default/converge.yml
- name: Converge eventflow_env role
  hosts: all
  become: true
  roles:
    - role: eventflow_env
EOF

cat <<'EOF' > infra/ansible/roles/eventflow_env/molecule/default/verify.yml
- name: Verify EventFlow ops config contract
  hosts: all
  become: true
  tasks:
    - name: Read rendered /etc/eventflow/ops.env
      ansible.builtin.slurp:
        src: /etc/eventflow/ops.env
      register: ops_env

    - name: Assert locked region and all 5 service/datastore ports are present
      ansible.builtin.assert:
        that:
          - "'AWS_DEFAULT_REGION=us-east-1' in (ops_env.content | b64decode)"
          - "'SERVICE_WEB_PORT=3000' in (ops_env.content | b64decode)"
          - "'SERVICE_BOOKING_API_PORT=4000' in (ops_env.content | b64decode)"
          - "'SERVICE_TICKET_WORKER_PORT=5000' in (ops_env.content | b64decode)"
          - "'PGPORT=5432' in (ops_env.content | b64decode)"
          - "'REDIS_PORT=6379' in (ops_env.content | b64decode)"
EOF
```

Run the full Molecule lifecycle (`create -> converge -> idempotence -> verify -> destroy`). The second application is important: it tests that the role has stopped making changes once the container reaches the requested state.

```bash
cd infra/ansible/roles/eventflow_env
molecule test
```

### 3. Gate 4: Dry-Run Against Target Host (`--check --diff`)

After the local checks, preview the playbook against the selected bastion. Check mode simulates supported changes and diff shows the proposed content; review the preview before the real apply. It is not a substitute for the Molecule run because it tests a different environment.

```bash
cd infra/ansible
ansible-playbook -i inventories/dev/hosts.ini playbooks/bastion.yml --check --diff
```

---

## Verification Checklist

Run the four validation commands from `infra/ansible`; the nested Molecule command runs its full lifecycle. A clean syntax/lint/Molecule result and a reviewed host preview provide evidence to proceed, but the preview must still be examined for unexpected changes.

```bash
cd infra/ansible

ansible-playbook -i inventories/dev/hosts.ini --syntax-check playbooks/bastion.yml
ansible-lint playbooks/bastion.yml
ansible-playbook -i inventories/dev/hosts.ini playbooks/bastion.yml --check --diff
(cd roles/eventflow_env && molecule test)
```

**Expected output:**

```text
playbook: playbooks/bastion.yml
Passed: 0 failure(s), 0 warning(s) on ... files.
PLAY RECAP: eventflow-dev-bastion : ok=... changed=0 unreachable=0 failed=0
INFO     Idempotence completed successfully.
INFO     Verifier completed successfully.
```

---

The first line confirms the playbook was parsed, and the lint line reports no lint failures or warnings. Molecule's idempotence and verifier messages confirm the role's second pass made no changes and its assertions passed. The check-mode recap reports the host-level preview result.

## Production Gotchas

If one gate fails, use the corresponding symptom and next action rather than treating every failure as a syntax problem:

1. **Assuming `--check` mode succeeds cleanly when a task depends on a previous task's output.**
   - *Symptom:* Task 2 fails during `--check` because Task 1 (`unarchive` or `apt`) was simulated rather than executed, so `/usr/local/bin/helm` does not exist yet.
   - *Fix:* Guard read-only probe commands with `check_mode: false` and handle missing binaries via `failed_when: false` (as done in `roles/bastion_tools/tasks/main.yml`).
2. **Skipping the `idempotence` step inside Molecule.**
   - *Symptom:* A role passes `converge` and `verify` on Run 1, then breaks production or loops handler restarts when executed twice.
   - *Fix:* Always run the full `molecule test` sequence (which automatically runs `converge` a second time and fails if `changed > 0`).
3. **Hardcoding `ansible_user` or `hosts: all` inside playbooks.**
   - *Symptom:* Running a bastion hardening playbook accidentally targets an unrelated host in inventory and locks out access.
   - *Fix:* Always target explicit inventory groups (`hosts: role_bastion`) and support `--limit <hostname>` during staged rollouts.

## Takeaways

- Syntax, lint, containerized role testing, and a target-host preview answer different questions.
- Keep Molecule's idempotence phase in the lifecycle; first-pass success alone does not prove repeatability.
- Review `--check --diff` output before applying changes to AWS hosts.
