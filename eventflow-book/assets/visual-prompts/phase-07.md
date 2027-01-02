# Phase 07 — Ruled-Notebook Visual Card Prompts

Ready-to-paste prompts for generating optional hand-drawn, top-down ruled-notebook study cards matching the EventFlow Visual Playbook style.

**Shared Style Suffix (append to any prompt below):**
> Top-down flat-lay photo of a clean ruled notebook page on warm cream paper (`#fffdf7`), subtle pale-blue horizontal lines and thin pink left margin line, neat dark-navy (`#1e3a8a`) technical pen handwriting and crisp rounded boxes, minimal pastel highlight accents (sky blue, mint green, soft amber), small pill badge in the top-left reading `PHASE 07 • ANSIBLE CONFIG`, zero clutter, crisp legibility, A4 vertical composition.

---

## Card 7.1 — Agentless Push Architecture & SSH Hardening
Draw a left-to-right flow: `Control Node (aws_ec2.yml + playbooks/bastion.yml)` -> `Secure Transport (SSH Key OR AWS SSM Tunnel — zero inbound ports)` -> `eventflow-dev-bastion` showing bulleted hardening rules (`PermitRootLogin no`, `PasswordAuth no`, `fail2ban active`). Bottom banner: `Key Takeaway: Discover EC2 hosts by tag in us-east-1 and prefer SSM so port 22 stays closed.`

## Card 7.2 — Idempotent Roles, Jinja2 Templates & Handlers
Draw a clean Ansible role folder card (`defaults/`, `templates/`, `tasks/`, `handlers/`) feeding two side-by-side run badges: `Run 1: changed=3` and `Run 2: changed=0, failed=0` stamped with a green checkmark `TRUE IDEMPOTENCY`. Add a tiny sticky note: `Always validate command tasks with changed_when`. Bottom banner: `Key Takeaway: Running a playbook twice must always report changed=0.`

## Card 7.3 — Bastion & EventFlow Diagnostic Tooling
Draw a toolbox sheet centered on `EventFlow Bastion (SSM-managed)` with neat pill badges fanning out to target services: `psql 16 -> RDS :5432`, `redis-cli 7 -> Redis :6379`, `kubectl 1.31 / helm 3.16 -> EKS`, and `curl / jq / tcpdump -> packet triage`. Include a tiny warning sticky note: `Match psql 16 to RDS 16!`. Bottom banner: `Key Takeaway: Debug private services from a hardened SSM bastion, never open DBs publicly.`

## Card 7.4 — Secrets Management with Ansible Vault
Draw a 3-stage security card: **1. Git Repo** (`vars.yml` plaintext names + `vault.yml` `$ANSIBLE_VAULT;1.1;AES256`) plus a separate red key card underneath (`vault-pass.txt chmod 0600 OUTSIDE Git`) -> **2. In-Memory Run** (`Decrypt in RAM` + `no_log: true, diff: false`) -> **3. Target Host** (`/etc/eventflow/secrets.env mode 0600`). Bottom banner: `Key Takeaway: Encrypt secrets with Vault and always set no_log: true on secret tasks.`

## Card 7.5 — Verification Pipeline: Lint, Check & Molecule
Draw a 5-step quality gate flowchart: `1. --syntax-check` -> `2. ansible-lint` -> `3. Molecule (Docker ubuntu test + verify ports)` -> `4. --check --diff` -> `5. Real Apply`. Underneath, list the 5 verified EventFlow ports checked by `verify.yml` (`:3000`, `:4000`, `:5000`, `:5432`, `:6379`). Bottom banner: `Key Takeaway: Prove roles idempotent in Docker before touching live AWS hosts.`
