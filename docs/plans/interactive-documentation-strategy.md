# Interactive Documentation Strategy

## Purpose

Convert the repository's Markdown lessons, lab guides, challenge files, architecture books, and troubleshooting notes into a consistent interactive learning site without rewriting or replacing the source Markdown.

The result should feel like the existing DevOps 2027 interactive pages:

- hand-drawn, whiteboard-style diagrams;
- searchable topic indexes;
- beginner, hands-on, and production panels;
- clickable important points;
- zoom and previous/next navigation;
- direct links to source Markdown;
- static output that works on localhost and GitHub Pages.

---

## Repository Inventory

The initial transformation scope is:

| Collection | Markdown | Recommended presentation |
| --- | ---: | --- |
| `eventflow-book/book/` | 65 | Chapter-level guided flow plus architecture diagrams |
| `100-days-aws/` | 50 | Day challenge cards with task, evidence, and verification |
| `100-days-dev-ops/` | ~43 | Day challenge cards with learning and troubleshooting |
| `100-days-ml-ops/` | ~7 | Pipeline and experiment flow diagrams |
| `dev-ops-book/phases/` | 13+ | Phase roadmap and runnable lab pages |
| `ultimate-linux-guide/` | 15 | Topic guide with command panels |
| `kode kloud practice/` | 2 | Task and verification cards |
| `devops-2027-roadmap/` | 27 | Existing interactive 3-panel diagrams |
| Root and other Markdown | variable | Audit before generation |

Source Markdown remains the content authority. Generated HTML, SVG, and indexes are build artifacts or committed derived views.

---

## Architecture

```text
Markdown sources
  -> inventory scanner
  -> frontmatter/content parser
  -> important-point extractor
  -> presentation classifier
  -> diagram and panel planner
  -> interactive HTML/SVG generator
  -> link and accessibility validator
  -> searchable static learning site
```

Recommended root structure:

```text
/
  scripts/
    build_interactive_docs.py
    validate_interactive_docs.py
  interactive-docs/
    index.html
    manifest.json
    assets/
      style.css
      app.js
      sketch.css
    collections/
      100-days-aws/
      100-days-dev-ops/
      eventflow-book/
      ultimate-linux-guide/
      devops-2027-roadmap/
  docs/
    plans/
    templates/
  AGENTS.md
  SKILLS.md
  agents/
  skills/
  .github/
    workflows/
```

Keep generated output outside source folders until a collection is reviewed. Once stable, add each collection to GitHub Pages or a combined static site.

---

## Presentation Patterns

Use more than one template instead of showing every document as a generic card.

### 1. Learning Day

For numbered AWS, DevOps, and MLOps lessons:

1. Objective
2. Prerequisites
3. Important concepts
4. Ordered actions
5. Verification
6. Troubleshooting
7. Source link

### 2. Linux or Command Guide

For command and administration chapters:

1. Mental model
2. Command pipeline
3. Example input/output
4. Common mistakes
5. Verification
6. Related topics

### 3. Architecture Chapter

For EventFlow and DevOps architecture:

1. Actors and boundary
2. Request or deployment flow
3. State and storage
4. Failure/recovery path
5. Advanced production controls

### 4. Hands-On Lab

For Terraform, Kubernetes, CI/CD, Docker, and Ansible:

1. Desired state
2. Setup
3. Execute
4. Verify
5. Break and troubleshoot
6. Cleanup

### 5. Three-Panel Concept

For reusable skill topics:

1. Beginner mental model
2. Hands-on sequence
3. Advanced production view

---

## Markdown Extraction Rules

The generator should:

- preserve headings and code blocks;
- convert ordered and unordered lists into panel points;
- detect titles from the first heading or filename;
- classify sections such as objective, prerequisites, steps, verification, troubleshooting, and related topics;
- extract screenshots into image cards or step thumbnails;
- use existing relative image paths;
- create a table of contents for long pages;
- retain every source link and code sample;
- never modify source Markdown as part of a normal build.

Only missing or ambiguous content should fall back to a generic “Important point” panel.

---

## Agent Strategy

Create four specialized agent roles and keep each role narrow.

### 1. Documentation Inventory Agent

- scans Markdown recursively;
- identifies title, structure, links, images, and broken references;
- produces `manifest.json`;
- avoids changing content.

### 2. Content Interaction Agent

- extracts important points;
- separates learning, lab, verification, troubleshooting, and interview content;
- chooses a presentation template;
- produces structured intermediate JSON.

### 3. Visual Diagram Agent

- applies the hand-drawn whiteboard skill;
- proposes actors, boxes, pipelines, databases, arrows, and micro-captions;
- creates SVG or HTML panels;
- prevents dense text and unsupported visual claims.

### 4. Documentation QA Agent

- opens local pages;
- checks all links and image references;
- checks mobile and desktop layout;
- validates HTML and JavaScript;
- reports missing source references or visual overload.

The custom agent definition belongs at [`agents/`](../../agents/).

---

## Skill Strategy

Create two reusable repository skills.

### Interactive Markdown Skill

Location:

```text
skills/interactive-markdown/SKILL.md
```

Responsibilities:

- scan Markdown;
- extract important points;
- choose a presentation template;
- generate accessible HTML and navigation;
- link back to source Markdown.

### Hand-Drawn Interactive Diagram Skill

Location:

```text
skills/interactive-sketch-diagram/SKILL.md
```

Responsibilities:

- follow the existing `skills/SKETCH-DIAGRAM-SKILL.md` aesthetic;
- use loose hand-drawn borders and sparse pastel markers;
- maintain 2–4 readable panels;
- add clickable important-point details;
- include micro-captions on arrows.

The skills and agents should share one manifest and one CSS/JavaScript library to keep every collection visually consistent.

---

## Reuse and Consistency

Shared components:

- `search`
- `module filter`
- `previous/next`
- `zoom`
- `print`
- `source Markdown link`
- `important-point drawer`
- `mobile panel stack`
- `breadcrumbs`
- `keyboard navigation`
- `dark or light whiteboard palette`

Shared metadata:

```json
{
  "source": "100-days-aws/002.md",
  "title": "Create Security Group",
  "collection": "100-days-aws",
  "template": "learning-day",
  "difficulty": "beginner",
  "topics": ["aws", "security-group", "ec2"],
  "diagram": "interactive-docs/collections/100-days-aws/002/interactive.html"
}
```

---

## Rollout Plan

### Phase 1: Foundation

- create shared CSS and JavaScript;
- create the inventory/manifest script;
- add HTML validation;
- convert one AWS, one Linux, one DevOps, and one EventFlow example.

### Phase 2: Pilot Collections

- convert `100-days-aws/`;
- convert `100-days-dev-ops/`;
- convert `ultimate-linux-guide/`;
- add collection search and related-topic navigation.

### Phase 3: Full Book Conversion

- convert `eventflow-book/book/`;
- convert `dev-ops-book/phases/`;
- convert remaining MLOps and practice folders;
- add GitHub Pages deployment.

### Phase 4: Automation

- run a build on pull requests;
- detect broken Markdown links and missing images;
- rebuild pages only for changed source files;
- publish a manifest and progress report.

For the numbered AWS, DevOps, and MLOps challenge collections, follow the specific add-a-day workflow and ordering rules in [`100-days-interactive-plan.md`](./100-days-interactive-plan.md). New lessons should use [`100-day-markdown-template.md`](../templates/100-day-markdown-template.md); existing lessons remain unchanged.

---

## Local and CI Commands

```bash
# Preview the complete static site
python3 -m http.server 4173 --directory interactive-docs

# Intended build commands
python3 scripts/build_interactive_docs.py --all
python3 scripts/validate_interactive_docs.py --root interactive-docs

# GitHub Pages
# Use interactive-docs/ as the Pages artifact
```

Use the DevOps 2027 static pages as a visual reference. The repository-wide builder and validator are implemented at `scripts/build_interactive_docs.py` and `scripts/validate_interactive_docs.py`; local preview and GitHub Pages deployment instructions are in the root README.

---

## Acceptance Criteria

A converted collection is complete when:

- every source Markdown file has a manifest entry;
- every generated page links back to its source;
- all images and code blocks remain readable;
- no important source point is omitted;
- every diagram has 2–4 readable panels;
- all links and local assets resolve;
- desktop and mobile layouts are usable;
- keyboard focus is visible;
- the static site works from localhost and GitHub Pages;
- source Markdown remains the recoverable authority;
- a changed Markdown file triggers a rebuild.
