# Nautilus Stratos DC — iptables Configuration Notes

## Task completed successfully

Configured firewall rules on all three application servers to allow Apache traffic on TCP port `8083` only from the Load Balancer (`stlb01`), while rejecting traffic from other sources.

### Values used for this successful lab run

| Item | Value |
|---|---|
| App servers | `stapp01`, `stapp02`, `stapp03` |
| Load Balancer | `stlb01` |
| Load Balancer IP | `10.244.221.15` |
| Protected TCP port | `8083` |
| Firewall backend observed previously | `iptables-legacy` |
| Persistent rules file | `/etc/sysconfig/iptables` |
| Persistence service | `iptables` |

> **Important:** These IP and port values are specific to this successful run. Nautilus lab values can change on a later attempt. Always retrieve the current `stlb01` IP and read the current task's port before applying rules.

---

## 1. Find the current Load Balancer IP

Run this from the Jump host:

```bash
getent hosts stlb01
```

Example output from this run:

```text
10.244.221.15   stlb01.2qtgort3qvf6dk6f.svc.cluster.local
```

Use the IP returned by the current lab. Do not reuse an IP from an earlier task.

## 2. Connect to each application server

From the Jump host, connect to each host in turn:

```bash
ssh tony@stapp01
ssh steve@stapp02
ssh banner@stapp03
```

Run the installation, firewall, and persistence steps on **each** app server.

## 3. Install iptables packages

```bash
sudo yum install -y iptables iptables-services
```

Verify the installed packages and selected command backend:

```bash
iptables --version
rpm -qa | grep -i iptables
```

The earlier environment reported:

```text
iptables v1.8.10 (legacy)
```

Package names can differ by repository and operating-system packaging. Verify that the `iptables` command is available and that `iptables-services` is installed. Do not switch between legacy and nft backends without first checking which backend contains the active rules.

## 4. Add the allow and reject rules

For this successful run, the current values were:

- LBR source IP: `10.244.221.15`
- TCP port: `8083`

Commands:

```bash
# Allow the Load Balancer to connect to TCP/8083.
sudo iptables -C INPUT -p tcp -s 10.244.221.15 --dport 8083 -j ACCEPT 2>/dev/null || \
sudo iptables -I INPUT 1 -p tcp -s 10.244.221.15 --dport 8083 -j ACCEPT

# Reject all other sources connecting to TCP/8083.
sudo iptables -C INPUT -p tcp --dport 8083 -j REJECT 2>/dev/null || \
sudo iptables -I INPUT 2 -p tcp --dport 8083 -j REJECT
```

### Why rule order matters

iptables processes rules from top to bottom and applies the first matching rule.

The allow rule must be before the reject rule:

```text
1  ACCEPT  tcp  --  10.244.221.15  0.0.0.0/0  tcp dpt:8083
2  REJECT  tcp  --  0.0.0.0/0     0.0.0.0/0  tcp dpt:8083
```

The `-C` checks whether an exact rule already exists, preventing the same exact rule from being added again. It does not remove old or conflicting rules. If there are existing rules for the same port, inspect them before proceeding:

```bash
sudo iptables -L INPUT -n --line-numbers
sudo iptables -S INPUT
```

Do not flush the firewall (`iptables -F`) because that can remove unrelated or necessary rules.

## 5. Save rules and enable persistence

Run on each app server:

```bash
sudo iptables-save | sudo tee /etc/sysconfig/iptables > /dev/null
sudo systemctl enable --now iptables
```

This saves the current rules to `/etc/sysconfig/iptables` and enables the service to restore them at boot. The lab task does not require rebooting; do not reboot just to test persistence.

If `service iptables save` is unavailable, use the `iptables-save` command above.

## 6. Verify each app server

Run on each of `stapp01`, `stapp02`, and `stapp03`:

```bash
# Active INPUT rules
sudo iptables -L INPUT -n --line-numbers

# Rules saved for persistence
sudo grep '8083' /etc/sysconfig/iptables

# Package check
rpm -qa | grep -i iptables

# Persistence service state
sudo systemctl is-enabled iptables
sudo systemctl is-active iptables
```

Expected relevant rules:

```text
-A INPUT -s 10.244.221.15/32 -p tcp -m tcp --dport 8083 -j ACCEPT
-A INPUT -p tcp -m tcp --dport 8083 -j REJECT --reject-with icmp-port-unreachable
```

Expected service state:

```text
enabled
active
```

Confirm that both the active rules and saved rules contain the correct current LBR IP and port on **all three** servers.

---

## Troubleshooting notes

### 1. `service: command not found`

Some lab hosts do not provide the `service` command. Save and enable the rules with:

```bash
sudo iptables-save | sudo tee /etc/sysconfig/iptables > /dev/null
sudo systemctl enable --now iptables
```

### 2. `iptables-services` is installed but `iptables` command is missing

Install both packages:

```bash
sudo yum install -y iptables iptables-services
```

Then verify:

```bash
iptables --version
rpm -qa | grep -i iptables
```

On some EL9-based systems, repository package names may include `iptables-legacy` or `iptables-nft`. Check the installed command and active backend before changing anything.

### 3. Legacy and nft backends show different rules

Check:

```bash
iptables --version
sudo iptables-legacy -L INPUT -n --line-numbers
sudo iptables-nft -L INPUT -n --line-numbers
```

If `iptables --version` reports `(legacy)`, the legacy ruleset is the one used by the `iptables` command in that environment. A warning that legacy tables exist when listing nft rules means the two backends have separate rulesets.

Do not install, remove, or switch backends as a guess. First identify which backend has the active rules and ensure the persistence service restores that same ruleset.

### 4. Duplicate rules

Inspect before deleting anything:

```bash
sudo iptables -L INPUT -n --line-numbers
sudo iptables -S INPUT
```

Delete only verified duplicate entries. Rule numbers change after each deletion, so re-list the chain before using another line number. Save the corrected rules afterward:

```bash
sudo iptables-save | sudo tee /etc/sysconfig/iptables > /dev/null
```

### 5. Direct curl from the Jump host fails

A direct request from the Jump host to an app server's protected port may be rejected because the firewall permits only the LBR source IP. That alone does not prove the LBR rule is wrong.

Test through the actual Load Balancer only if it is configured to expose the relevant port. A local `curl` test from an app server also does not simulate traffic originating from the LBR.

### 6. Apache is not listening on the task port

Firewall rules do not start Apache or configure its listening port. Check separately:

```bash
sudo systemctl status httpd --no-pager -l
sudo ss -ltnp | grep ':8083'
sudo httpd -t
```

If Apache is not listening on the required port, diagnose its configuration and service separately. Do not change firewall rules to compensate for an Apache listener problem.

---

## Reusable checklist for future lab attempts

Before configuring a new attempt, record the current task values:

| Item | Current attempt |
|---|---|
| Protected port | `REPLACE_WITH_TASK_PORT` |
| Current `stlb01` IP | `REPLACE_WITH_GETENT_IP` |
| App servers | `stapp01`, `stapp02`, `stapp03` |

Checklist:

- [ ] Read the current task and identify its port.
- [ ] Run `getent hosts stlb01` from the Jump host.
- [ ] Install both `iptables` and `iptables-services` on all three app servers.
- [ ] Confirm the active iptables backend.
- [ ] Add the LBR ACCEPT rule before the port-specific REJECT or DROP rule.
- [ ] Check for old or conflicting rules on that port.
- [ ] Save to `/etc/sysconfig/iptables` on every app server.
- [ ] Enable and start the `iptables` service on every app server.
- [ ] Verify active rules, saved rules, packages, and service state on all three.
- [ ] Run the lab checker; do not reboot unless the task explicitly asks for it.

## Key lessons

1. **Never assume the port stays the same.** Previous runs used different ports, and the task may change them again.
2. **Never assume the LBR IP stays the same.** Resolve `stlb01` with `getent hosts stlb01` for every new attempt.
3. **Configure all three app servers.** A correct configuration on only one or two servers is incomplete.
4. **Rule order matters.** Put the LBR ACCEPT rule before the catch-all rule for the protected port.
5. **Persistence has two parts.** Save the rules and enable the `iptables` service.
6. **Do not flush all rules.** Preserve unrelated firewall rules.
7. **Do not switch firewall backends blindly.** Legacy and nft rulesets are separate.
8. **A failed direct curl from the Jump host may be expected.** The protected port is intended to accept traffic only from the LBR.
9. **Keep Apache and firewall troubleshooting separate.** The firewall controls access; Apache must independently be running and listening on the task port.

**Successful run reference:** TCP `8083`, LBR `10.244.221.15`, all three app servers configured, rules saved, and `iptables` service enabled.
