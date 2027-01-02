# dev-ops

Learning DevOps concepts through hands-on exercises and production-oriented projects.

## Primary Playbook (13 Phases · Complete)

See the [**EventFlow DevOps Engineering Visual Playbook**](eventflow-book/README.md) (`eventflow-book/`) for the complete 13-phase, 65-page visual playbook, 27 vector SVG architecture sheets, 13 ruled-notebook prompt sheets, and automated PDF CI workflow (`.github/workflows/build-pdf.yml`).

For an absolute beginner, start with the [**16-week hands-on DevOps roadmap**](skills/devops_absolute_beginner_hands_on_roadmap.md). It turns the DevOps 2027 blueprint into weekly Linux, Git, Bash, Docker, cloud, Terraform, Kubernetes, CI/CD, observability, and portfolio labs.

Use the [**DevOps 2027 learning workspace**](devops-2027-roadmap/README.md) for the complete folder structure, with beginner-to-advanced notes, hands-on lab plans, and diagram prompts for all 27 topics.

Repository guidance, plans, and templates are indexed in [**docs/**](docs/README.md). Agent and skill guidance is indexed in [**AGENTS.md**](AGENTS.md) and [**SKILLS.md**](SKILLS.md).

For adding future lessons to the AWS, DevOps, or MLOps day series, follow the [**100-Days Interactive Plan**](docs/plans/100-days-interactive-plan.md) and [**day template**](docs/templates/100-day-markdown-template.md).

## Legacy Standalone Lab Files

Standalone TicketFlow lab configs, Terraform files, Helm chart, Ansible roles, Dockerfile, and Python unit tests remain under [`dev-ops-book/phases/`](dev-ops-book/README.md) (verified by `.github/workflows/ticketflow-ci.yml`) until reviewed or migrated. The superseded TicketFlow book, visual notes, old SVGs, prebuilt PDFs, and `build-devops-book.yml` workflow have been removed.

## Repository Map

- [`100-days-aws/`](100-days-aws/) — AWS daily hands-on challenges and screenshots.
- [`100-days-dev-ops/`](100-days-dev-ops/) — DevOps daily lessons and findings.
- [`100-days-ml-ops/`](100-days-ml-ops/) — MLOps daily labs and findings.
- [`devops-2027-roadmap/`](devops-2027-roadmap/README.md) — interactive beginner-to-advanced roadmap.
- [`eventflow-book/`](eventflow-book/README.md) — complete visual DevOps playbook.
- [`ultimate-linux-guide/`](ultimate-linux-guide/README.md) — Linux topic guide.
- [`dev-ops-book/`](dev-ops-book/README.md) — retained standalone labs.
- [`kode kloud practice/`](<kode kloud practice/>) — practice task notes.
- [`docs/`](docs/README.md) — plans and reusable authoring templates.
- [`agents/`](agents/) and [`skills/`](skills/) — repository agent and skill definitions.
- [`scripts/`](scripts/) — interactive learning site builder and validator.
- [`.github/workflows/`](.github/workflows/) — CI and publishing workflows.

## Browse the learning site

Build and preview the site locally:

```bash
python3 -m pip install -r requirements-docs.txt
python3 scripts/build_interactive_docs.py
python3 scripts/validate_interactive_docs.py
python3 -m http.server 4173 --directory interactive-docs
```

Then open `http://localhost:4173`. The generated site includes a searchable collection index, responsive lesson pages, clickable section navigation, copyable code, image zoom, source links, and browser-local completion tracking.

The `Build and publish learning site` workflow rebuilds and validates on learning-content changes. To publish through GitHub Pages, set the repository Pages source to **GitHub Actions**. Pull requests run build and validation without deploying.
