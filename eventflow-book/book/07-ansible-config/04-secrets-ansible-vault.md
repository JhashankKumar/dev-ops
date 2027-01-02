# Phase 07 • Page 7.4 — Secrets Management with Ansible Vault

> **Goal:** Encrypt sensitive EventFlow variables in Git using `ansible-vault`, suppress credential leaks from stdout/logs with `no_log: true`, and enforce strict vault password file hygiene across developer laptops and CI.

## What Vault Protects

Ansible Vault encrypts the contents of a variables file so encrypted ciphertext can be stored in Git; the vault password is the separate key used to decrypt it at runtime. Keep that password out of the repository. Encryption alone does not prevent Ansible from displaying decrypted task data, so secret-consuming tasks also need the shown logging and diff controls.

The steps below keep password material outside the working tree, separate readable variable names from encrypted values, and restrict the task that writes runtime secrets.

---

## Mental Model / Visual Diagram

The encrypted file is decrypted by Ansible for the run, then a task writes selected values to the target. The `0600` file mode limits access to the resulting target file; `no_log` and `diff: false` suppress sensitive task output and diffs.

```text
group_vars/dev/vault.yml (AES256 encrypted in Git — SAFE to commit!)
          │
          ▼  (decrypted strictly in memory via ~/.vault_pass chmod 0600 or CI secret)
ansible-playbook ──▶ Template / Task (no_log: true suppresses stdout/diff!)
                                │
                                ▼
                    Target Host (/etc/eventflow/secrets.env · mode 0600)
```

![Ansible Vault Encryption and Role Decryption Flow](../../assets/diagrams/phase-07/ansible-vault-role-flow.svg)

---

## Hands-On Implementation

### 1. Create a Vault Password File Outside the Repo

Generate the password file outside the repository and restrict its permissions before pointing Ansible at it. This file unlocks the encrypted variables, so keeping it outside Git is essential even when the encrypted `vault.yml` is committed.

```bash
mkdir -p ~/.config/eventflow infra/ansible/group_vars/dev
openssl rand -base64 32 > ~/.config/eventflow/vault-pass.txt
chmod 600 ~/.config/eventflow/vault-pass.txt

# Point ansible.cfg or export env var for seamless commands
export ANSIBLE_VAULT_PASSWORD_FILE="${HOME}/.config/eventflow/vault-pass.txt"
```

### 2. Separate Public Variables from Vault Secrets

Keep non-secret environment settings and references in the committed `vars.yml`; store the actual secret values under the `vault_` names in `vault.yml`. Reviewers can then see which values the play expects without seeing their contents.

```yaml
# infra/ansible/group_vars/dev/vars.yml (plaintext — committed to Git)
eventflow_env_name: dev
eventflow_aws_region: us-east-1
eventflow_alert_webhook: "{{ vault_alert_webhook }}"
eventflow_db_app_password: "{{ vault_db_app_password }}"
eventflow_redis_auth_token: "{{ vault_redis_auth_token }}"
```

Create `vault.yml` with placeholders for this example, then encrypt it in place. Replace placeholders only with generated secrets in the real environment; do not put real secrets in the plaintext creation command or commit plaintext:

```bash
cat <<'EOF' > infra/ansible/group_vars/dev/vault.yml
vault_alert_webhook: "https://hooks.example.com/services/REPLACE/ME/EVENTFLOW"
vault_db_app_password: "replace-with-generated-db-password"
vault_redis_auth_token: "replace-with-generated-redis-token"
EOF

# Encrypt in-place using AES256
ansible-vault encrypt infra/ansible/group_vars/dev/vault.yml \
  --vault-password-file "${HOME}/.config/eventflow/vault-pass.txt"
```

Use `view` to display decrypted content in stdout, or `edit` to edit and re-encrypt the file on close. Do not redirect decrypted output into a repository file:

```bash
# View in stdout only
ansible-vault view infra/ansible/group_vars/dev/vault.yml

# Edit inside $EDITOR (auto re-encrypts on close)
ansible-vault edit infra/ansible/group_vars/dev/vault.yml
```

### 3. Consume Secrets Safely with `no_log: true`

Vault protects the file at rest; it does not by itself hide task arguments or changed content during a run. Set both controls on every task that handles decrypted secrets. The example writes only the required runtime values and sets the destination mode to `0600`.

```yaml
# infra/ansible/roles/eventflow_env/tasks/secrets.yml
- name: Write EventFlow runtime secret file with strict permissions
  ansible.builtin.copy:
    dest: /etc/eventflow/secrets.env
    owner: root
    group: ubuntu
    mode: "0600"
    content: |
      DB_APP_PASSWORD={{ eventflow_db_app_password }}
      REDIS_AUTH_TOKEN={{ eventflow_redis_auth_token }}
      ALERT_WEBHOOK={{ eventflow_alert_webhook }}
  no_log: true
  diff: false
```

### 4. Git Pre-Commit Guard (Prevent Unencrypted `vault.yml` Commits)

The script checks the staged version of each matching file for the Vault header and rejects a file that is not encrypted. Keep the password file separate; this guard checks encryption status, not whether the vault password is safe or whether a secret was accidentally copied elsewhere.

```bash
cat <<'EOF' > .git/hooks/pre-commit-vault-check.sh
#!/usr/bin/env bash
set -euo pipefail

for FILE in $(git diff --cached --name-only | grep -E 'vault\.ya?ml$' || true); do
  HEADER=$(git show ":${FILE}" | head -n 1)
  if [[ "$HEADER" != '$ANSIBLE_VAULT;'* ]]; then
    echo "BLOCKED: ${FILE} is NOT encrypted with ansible-vault!" >&2
    exit 1
  fi
done
echo "PASS: all staged vault files are AES256 encrypted"
EOF
chmod +x .git/hooks/pre-commit-vault-check.sh
```

---

## Verification Checklist

Check the encrypted file's header, add the listed password-file patterns to `.gitignore`, and run the guard against staged vault files. The header check verifies that the file is encrypted; it does not validate the decrypted values or automatically prove every secret-consuming task has logging protections.

```bash
# 1. Confirm first line starts with $ANSIBLE_VAULT;1.1;AES256
head -n 1 infra/ansible/group_vars/dev/vault.yml

# 2. Ensure vault password files can never be staged
printf 'vault-pass*\n.vault_pass*\n*.vault.txt\n' >> .gitignore

# 3. Run vault pre-commit check
git add infra/ansible/group_vars/dev/vault.yml 2>/dev/null || true
bash .git/hooks/pre-commit-vault-check.sh
```

**Expected output:**

```text
$ANSIBLE_VAULT;1.1;AES256
PASS: all staged vault files are AES256 encrypted
```

---

The first line identifies the Ansible Vault format and encryption; the `PASS` line means the staged vault files inspected by the script have the expected header.

## Production Gotchas

Treat these as separate failure modes: a correctly encrypted file can still be exposed by task output, and a correctly configured task cannot protect a password file committed alongside it.

1. **Passing `--diff` without `no_log: true` on secret templates.**
   - *Symptom:* CI logs print the entire decrypted `DB_APP_PASSWORD` and `REDIS_AUTH_TOKEN` in plaintext right into build artifacts visible to every repo viewer.
   - *Fix:* Put BOTH `no_log: true` and `diff: false` on every task touching decrypted Vault variables.
2. **Storing `vault-pass.txt` inside the Git working tree.**
   - *Symptom:* One careless `git add -A` commits both the encrypted vault AND its decryption key into the same repo.
   - *Fix:* Keep the password file outside the repo (`~/.config/eventflow/vault-pass.txt`, mode `0600`) locally, and inject it via GitHub Actions Secrets / AWS Secrets Manager in CI.
3. **Painful Git merge conflicts inside encrypted `vault.yml`.**
   - *Symptom:* Two engineers edit separate keys in `vault.yml`, producing an unmergeable ciphertext conflict.
   - *Fix:* For long-lived production application secrets (like EventFlow's DB/Redis credentials), prefer **AWS Secrets Manager + External Secrets Operator** (Phase 08/10), reserving Ansible Vault for host-bootstrap secrets.

## Takeaways

- Commit only encrypted vault data; keep the decryption password outside the repository with restrictive permissions.
- Use both `no_log: true` and `diff: false` on tasks that handle decrypted secrets.
- Treat Vault as a bootstrap-secret mechanism here; the note points to AWS Secrets Manager and External Secrets Operator for long-lived application secrets.
