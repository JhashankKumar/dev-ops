# DevOps for an Absolute Beginner: Hands-On 16-Week Roadmap

This roadmap turns the 2027 DevOps mastery blueprint into a beginner-first learning path. It uses the 50% fundamentals rule: spend the first 8 weeks building Linux, Git, shell, container, and automation habits before moving into cloud and advanced tools.

**Target:** 2–3 hours per day, 5–6 days per week  
**Goal:** Move from no DevOps experience to a working, documented portfolio project  
**Rules:** Practice every concept, use one project across the roadmap, and stop adding tools until the current lab is repeatable.

---

## 0. Your One-Sentence Definition

DevOps is the practice of helping teams deliver reliable software faster by combining planning, code, testing, deployment, operations, and feedback.

```text
Developer change
  -> Git commit
  -> Automated test and build
  -> Deployable artifact
  -> Safe environment rollout
  -> Metrics, logs, traces, and alerts
  -> Feedback and improvement
```

Do not begin with Kubernetes, Terraform, or a cloud console. First learn to operate a Linux machine and trace a change through a small application.

---

## 1. Learning Setup

Install:

- A Linux environment: WSL 2, Ubuntu VM, or Ubuntu laptop
- Git and GitHub
- Visual Studio Code
- Docker Desktop or Docker Engine
- A text editor and terminal
- Optional later: AWS account, `kubectl`, Terraform, Python, and Ansible

Create one practice repository:

```text
devops-beginner-lab/
  app/
  labs/
  runbooks/
  diagrams/
  README.md
```

Use a small web application, such as Flask, Node.js, or the repository's existing EventFlow app. Keep the application simple; the goal is to learn infrastructure and delivery, not application programming.

---

## 2. Foundations: Weeks 1–8

### Week 1: DevOps, SDLC, and Environments

**Learn**

- What DevOps solves and what developers, QA, security, and operations own
- Plan, code, build, test, release, deploy, operate, and monitor
- `development`, `test`, `staging`, and `production` environments
- CALMS: culture, automation, lean, measurement, sharing
- DORA: deployment frequency, lead time, change failure rate, and MTTR

**Hands-on**

1. Draw a request from a browser to an application to a database.
2. Label the change, build, test, deployment, and feedback stages.
3. Create two GitHub issues: “add health endpoint” and “document local startup.”
4. Define a success check for each issue.

**Exit check:** Explain why running in `development` does not prove an application is ready for `production`.

---

### Week 2: Linux, Files, and Permissions

**Learn**

- Filesystem layout: `/etc`, `/var`, `/opt`, `/home`, `/proc`
- Files and directories: `pwd`, `ls`, `cd`, `mkdir`, `cp`, `mv`, `rm`
- Users and permissions: `chmod`, `chown`, and `sudo`
- Processes and resources: `ps`, `top`, `free`, `df`, `du`
- Package installation and SSH

**Practice**

```bash
pwd
ls -la
mkdir -p ~/devops-lab/logs
df -h
free -h
top
ps aux
ssh-keygen -t ed25519
```

**Hands-on**

1. Create a normal user for a small service.
2. Give it read/write access only to its own folder.
3. Start a local web server and verify it over loopback.
4. Stop it, then prove the process and listening port are gone.

**Exit check:** Troubleshoot a permission or process problem without reinstalling the operating system.

---

### Week 3: Networking and Troubleshooting

**Learn**

- DNS, IP addresses, ports, TCP, HTTP, and TLS
- Localhost, public/private networks, firewalls, and proxies
- `curl`, `dig`, `ss`, `ping`, and `traceroute`

**Hands-on**

```bash
ip addr
ss -tulpn
dig example.com
curl -v http://localhost:8080
curl -I https://example.com
```

Run a health check script. Intentionally stop the service and verify that the script reports failure.

**Exit check:** Given a broken HTTP service, identify whether DNS, listening sockets, HTTP response, or application logs are failing.

---

### Week 4: Git and GitHub

**Learn**

- Working directory, staging area, local repository, and remote repository
- `init`, `clone`, `status`, `add`, `commit`, `push`, `pull`
- Branches, merges, merge conflicts, pull requests, and branch protection
- Tags and semantic versions: `MAJOR.MINOR.PATCH`

**Hands-on**

```bash
git init
git switch -c lab/health-check
git add .
git commit -m "Add health check"
git push -u origin lab/health-check
```

Create a pull request, require a review, and resolve one merge conflict. Add a `.gitignore` and never commit secrets.

**Exit check:** Recover a deleted branch or commit using `git reflog`.

---

### Week 5: Bash Automation

**Learn**

- Pipes, redirection, exit codes, variables, conditions, loops, and functions
- `grep`, `sed`, `awk`, `cut`, `sort`, `uniq`, `jq`, and `cron`
- Defensive scripting: `set -euo pipefail`

**Hands-on**

Create `labs/health-check.sh` that:

1. Accepts a URL argument.
2. Calls `curl`.
3. Returns success only for HTTP 200–399.
4. Prints a timestamp and result.
5. Exits with a meaningful non-zero status on failure.

```bash
set -euo pipefail

url="${1:?Usage: $0 URL}"
if curl --fail --silent --show-error "$url" >/dev/null; then
  echo "$(date -Is) healthy $url"
else
  echo "$(date -Is) unhealthy $url" >&2
  exit 1
fi
```

**Exit check:** Make an automation script repeatable and safe to rerun.

---

### Week 6: Docker Foundations

**Learn**

- Container versus virtual machine
- Images, containers, layers, registries, volumes, and networks
- `FROM`, `RUN`, `COPY`, `CMD`, `USER`, `EXPOSE`
- `build`, `run`, `ps`, `logs`, `exec`, `stop`, `rm`

**Hands-on**

```bash
docker build -t beginner-app:lab .
docker run --rm -p 8080:8080 beginner-app:lab
docker ps
docker logs <container-id>
docker exec -it <container-id> sh
```

Requirements:

- Use `.dockerignore`.
- Run the container as a non-root user.
- Add a health endpoint.
- Inspect container logs instead of SSHing into the container.

**Exit check:** Build the same image twice and explain Docker layer caching.

---

### Week 7: Docker Compose and Configuration

**Learn**

- Multi-service applications
- Bridge networks
- Bind mounts and named volumes
- Environment variables and secrets
- Service dependencies and health checks

**Hands-on**

Create a Compose stack with:

- One web application
- One database
- One health check
- A persistent database volume
- A non-default application port

```bash
docker compose up --build
docker compose ps
docker compose logs -f
docker compose down
docker compose down -v
```

**Exit check:** Restart a service and confirm application data persists only when the correct volume is retained.

---

### Week 8: GitHub Actions CI

**Learn**

- Workflows, events, jobs, steps, actions, and runners
- Pull request checks and branch protection
- Secrets versus normal variables
- Caching and build matrices

**Hands-on**

Create a workflow that runs on pull requests and pushes:

1. Checks out code.
2. Runs tests.
3. Builds the container image.
4. Reports success or failure on the pull request.

**Exit check:** Intentionally break a test and prove GitHub blocks the merge.

---

## 3. Deployment and Cloud: Weeks 9–12

### Week 9: Choose AWS or Azure

Choose AWS for broad job-market coverage or Azure if your target organization uses Microsoft tools.

**Learn**

- Regions and availability zones
- Shared responsibility
- IAM users, groups, roles, and least privilege
- Virtual machines, virtual networks, object storage, and load balancing
- Security groups or network security groups

**Hands-on**

Create a sandbox account or low-cost lab:

1. Add billing alerts.
2. Create a limited IAM role.
3. Launch a Linux VM.
4. SSH to it.
5. Host a container on a private network.
6. Route HTTP traffic through a load balancer.
7. Destroy everything.

**Exit check:** Explain which security controls are yours and which the cloud provider owns.

---

### Week 10: Infrastructure as Code with Terraform

**Learn**

- Declarative infrastructure
- `init`, `plan`, `apply`, and `destroy`
- Variables, outputs, resources, data sources, modules
- State and remote state locking
- Drift and imports

**Hands-on**

Write Terraform that creates:

- A network
- A private subnet
- A load balancer or public entry point
- A Linux instance or serverless container
- A storage bucket

```bash
terraform fmt
terraform validate
terraform init
terraform plan
terraform apply
terraform destroy
```

**Exit check:** Make infrastructure changes through Terraform rather than clicking in the cloud console.

---

### Week 11: Kubernetes Basics

**Learn**

- API server, scheduler, controller manager, `etcd`, and nodes
- Pods, Deployments, ReplicaSets, Services, ConfigMaps, Secrets
- Namespaces, probes, requests, limits, and logs

**Hands-on**

Use Docker Desktop Kubernetes or `kind` locally:

```bash
kubectl get nodes
kubectl apply -f k8s/
kubectl get pods
kubectl get services
kubectl logs deployment/beginner-app
kubectl describe pod <pod-name>
kubectl rollout status deployment/beginner-app
kubectl rollout undo deployment/beginner-app
```

Deploy three replicas behind a `ClusterIP` or local load balancer. Delete one pod and prove the Deployment recreates it.

**Exit check:** Diagnose a pod using `get`, `describe`, and `logs` without guessing.

---

### Week 12: Configuration Management and CD

**Learn**

- Ansible inventory, modules, playbooks, roles, variables, handlers, and idempotency
- Continuous delivery versus continuous deployment
- GitHub Actions deployment stages and approvals
- OIDC keyless cloud authentication
- Rollback and deployment gates

**Hands-on**

Use Ansible to configure one Linux VM:

1. Install packages.
2. Create a service account.
3. Copy configuration.
4. Start the service.
5. Run the playbook twice and prove the second run makes no changes.

Then add a GitHub Actions deployment stage that builds, pushes, and deploys only after tests pass.

**Exit check:** Explain why an automated deploy should stop before a production rollout if tests fail.

---

## 4. Operations and Portfolio: Weeks 13–16

### Week 13: Observability

**Learn**

- Monitoring versus observability
- Metrics, logs, and traces
- Prometheus scrape model
- Grafana dashboards
- Four golden signals: latency, traffic, errors, saturation
- SLIs, SLOs, and error budgets

**Hands-on**

Expose `/metrics`, collect HTTP request count and latency, and create an alert for elevated error rate. Add structured JSON logs and send a request ID through the application.

**Exit check:** Use metrics to detect a problem, logs to find evidence, and a runbook to respond.

---

### Week 14: Python for Automation

**Learn**

- When Python is better than Bash
- Virtual environments, dictionaries, lists, JSON, YAML, and HTTP calls
- `subprocess`, `argparse`, logging, exceptions, and `pytest`

**Hands-on**

Build a VM health reporter that:

- Reads CPU, memory, and disk values.
- Reports structured JSON.
- Exits non-zero when a threshold fails.
- Sends a human-readable log or email/Slack notification.
- Includes unit tests.

**Exit check:** Run the same automation locally and in a VM with no hidden path assumptions.

---

### Week 15: Security and Reliability

**Learn**

- Secrets management
- TLS and encryption
- Least privilege
- Image and infrastructure scanning
- Rollback, backups, disaster recovery, and incident review

**Hands-on**

Run:

- A container image scanner such as Trivy.
- An infrastructure policy scanner such as Checkov.
- Kubernetes manifest validation.
- Secret scanning.

Create a rollback and incident runbook. Run one failure drill, then write a blameless postmortem.

**Exit check:** Identify and fix at least one security or reliability issue found by a tool.

---

### Week 16: Capstone and Interview Readiness

Build one complete portfolio flow:

```text
Developer
  -> Pull Request
  -> GitHub Actions
     -> Tests
     -> Container build
     -> Image and IaC scans
  -> Container registry
  -> Terraform infrastructure
  -> Kubernetes deployment
  -> Service and health checks
  -> Metrics, logs, traces, and alerts
  -> Runbook and rollback
```

The repository should include:

- Application source or a simple included demo app
- Dockerfile and Compose stack
- GitHub Actions workflow
- Terraform module
- Kubernetes manifests
- Ansible playbook
- Python health checker
- Architecture diagram
- Failure and rollback runbooks
- A README showing commands and screenshots

Practice these explanations:

1. What problem does each tool solve?
2. What did you manually configure?
3. What is automated?
4. What happens when a pod fails?
5. What happens when a deployment fails?
6. How do you secure secrets and cloud access?
7. How do you measure success and recovery?

---

## 3 Beginner Projects, in Order

### Project 1: Linux Health Check

Build a Bash and Python script that reports CPU, memory, disk, service status, and HTTP health.

### Project 2: Containerized Web Stack

Containerize a web application and database with Compose. Add logs, health checks, volumes, and CI tests.

### Project 3: Deploy and Operate

Provision infrastructure with Terraform, deploy with GitHub Actions, run the app on Kubernetes or a VM, and add basic monitoring and rollback.

---

## Weekly Deliverable Template

At the end of every week, commit:

1. A short `NOTES.md` explaining the concept in plain English.
2. One runnable lab.
3. A test or verification command.
4. A screenshot or terminal transcript.
5. One mistake or troubleshooting lesson.
6. A diagram or flow.

---

## Recommended Beginner Whiteboard Diagram

Use this prompt with the sketch diagram skill:

```text
An educational technical whiteboard sketch infographic titled
"DevOps Learning Flow for a Beginner".

Overall Layout:
- Top center: prominent hand-lettered bold sketchy ink title
- A conversational subtitle: "Learn one flow at a time, then combine them"
- Three widely spaced loose hand-sketched dashed panel boxes
- Clean white background, natural margin padding, sparse pastel marker
  accents, slightly imperfect hand-drawn lines, and ample negative space

Panel 1: "Foundation"
- Draw a Linux terminal, Git branches, Bash pipe chain, Docker whale-like
  container box, and GitHub pull request
- Add curved arrows labeled "operate", "version", "automate", and "package"
- Bottom caption: "The hands-on base: run, inspect, change, and repeat"

Panel 2: "Automate Delivery"
- Draw cloud and Terraform boxes, GitHub Actions pipeline steps, container
  registry, and Kubernetes cluster
- Add arrows labeled "plan", "test", "push", "deploy", and "verify"
- Bottom caption: "Infrastructure and software become repeatable systems"

Panel 3: "Operate and Improve"
- Draw metrics, logs, and traces entering an observability box
- Draw an alert, incident response person, runbook, rollback arrow, and
  postmortem loop
- Add tiny annotations such "why is it slow?", "is this healthy?",
  "roll back safely", and "learn and improve"
- Bottom caption: "Measure, respond, recover, and feed learning back"

Style:
- Casual architectural hand-lettering
- High-contrast black ink
- Soft lavender, mint green, sky blue, and warm amber accents
- Felt-tip and fine-liner texture
- Organic curved arrows with micro-caption labels
- No gradients, stock art, or dense text blocks
```

---

## Tools to Master Later

After the 16-week base is comfortable, add depth only when needed:

- Helm and Argo CD or Flux
- Prometheus, Grafana, Loki, and OpenTelemetry
- AWS EKS or Azure AKS
- Ansible roles and Vault
- Python `boto3`, Kubernetes SDK, and `pytest`
- OpenID Connect and workload identity
- Karpenter, HPA, Network Policies, and RBAC
- Trivy, Checkov, SBOMs, and secret scanning
- AgentOps only after a reliable CI/CD and operations baseline exists

Do not try to learn every tool. Become fluent in one working stack and learn how to transfer that reasoning to alternatives.
