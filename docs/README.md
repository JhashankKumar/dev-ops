# Documentation

This folder contains repository-wide plans and reusable authoring templates. Learning content remains in its subject-specific collections at the repository root.

## Plans

- [Interactive documentation strategy](./plans/interactive-documentation-strategy.md) — repository-wide design, agent roles, rollout, and publishing approach.
- [100-days interactive plan](./plans/100-days-interactive-plan.md) — how AWS, DevOps, and MLOps day files map into interactive learning series.

## Templates

- [100-day Markdown template](./templates/100-day-markdown-template.md) — consistent format for new numbered lessons.

## Repository navigation

- [Root README](../README.md) — project overview and entry points.
- [Agent index](../AGENTS.md) — how to use repository agents.
- [Skill index](../SKILLS.md) — how to use repository skills.
- [Agent definitions](../agents/) — task-focused agents.
- [Skills](../skills/) — reusable skills.
- [GitHub workflows](../.github/workflows/) — CI and publishing automation.
- [Learning site builder](../scripts/build_interactive_docs.py) and [validator](../scripts/validate_interactive_docs.py).
- [Builder dependencies](../requirements-docs.txt).

## Root structure

```text
/
  100-days-aws/             # AWS day lessons and images
  100-days-dev-ops/         # DevOps day lessons
  100-days-ml-ops/          # MLOps day lessons
  devops-2027-roadmap/      # Interactive DevOps learning roadmap
  eventflow-book/           # Visual DevOps book sources and assets
  ultimate-linux-guide/     # Linux learning guide
  dev-ops-book/             # Retained standalone labs
  kode kloud practice/      # Practice task notes
  docs/
    plans/                  # Repository and learning-series plans
    templates/              # Reusable authoring templates
  agents/                   # Repository agent definitions
  skills/                   # Repository skills and visual guidance
  .github/workflows/        # CI and publishing automation
```

Keep new subject-specific learning material in the matching collection. Put cross-repository plans in `docs/plans/` and reusable content templates in `docs/templates/`.

## Learning collections

- [100 Days AWS](../100-days-aws/)
- [100 Days DevOps](../100-days-dev-ops/)
- [100 Days MLOps](../100-days-ml-ops/)
- [DevOps 2027 roadmap](../devops-2027-roadmap/README.md)
- [EventFlow book](../eventflow-book/README.md)
- [Ultimate Linux Guide](../ultimate-linux-guide/README.md)
- [Standalone DevOps labs](../dev-ops-book/README.md)
- [Kode Kloud practice](<../kode kloud practice/>)
