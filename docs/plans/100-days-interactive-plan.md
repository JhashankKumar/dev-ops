# 100-Days Series: Interactive Learning Plan

## Goal

Make `100-days-aws/`, `100-days-dev-ops/`, and `100-days-ml-ops/` browseable as one interactive learning experience while preserving each Markdown file as the source of truth.

When a new numbered Markdown file is added, the matching day should appear in the series index, be connected to its actual previous and next day, and display its instructions, screenshots, commands, and verification in the existing hand-drawn interactive style.

## Current State

- The three series are separate source collections with numbered Markdown files.
- Their content is not uniform: AWS lessons often include console steps and screenshots, DevOps lessons include commands and troubleshooting, and MLOps lessons can be task-oriented with a generic heading such as `Solution`.
- `My Findings/` contains supporting notes, not numbered days; keep those out of the day sequence and link them as optional related material.
- The DevOps 2027 pages demonstrate the desired interactive feel.
- `scripts/build_interactive_docs.py` generates the interactive site for all nine learning collections; `scripts/validate_interactive_docs.py` checks generated links and assets.
- `.github/workflows/publish-learning-site.yml` builds and validates on pull requests and deploys from `main`. Enable GitHub Pages with **GitHub Actions** as its source to publish.
- The builder currently rebuilds the full site rather than incrementally rebuilding only changed pages.

## Desired Site Structure

```text
interactive-docs/
  index.html
  manifest.json
  collections/
    100-days-aws/
      index.html
      pages/
        001.html
        002.html
    100-days-dev-ops/
      index.html
      pages/
        001.html
    100-days-ml-ops/
      index.html
      pages/
        001.html
  source/
    100-days-aws/
    100-days-dev-ops/
    100-days-ml-ops/
```

Keep the original source paths unchanged. A generated page must link back to its `.md` source. Resolve screenshot links relative to the source Markdown file, not relative to the generated page.

## Interactive Day Page

Use the `learning-day` template with:

1. **Objective** — what the learner is asked to accomplish.
2. **Important points** — key ideas extracted from the source, shown as clickable notes.
3. **Steps** — preserve order, commands, and screenshots.
4. **Verify** — show explicit evidence or checks if present.
5. **Troubleshoot** — retain source-provided failure cases and warnings.
6. **Takeaways and related material** — when supplied by the source.
7. **Source link** — open the original Markdown.

For a console challenge, make the sequence and screenshots the visual focus. For a command-heavy lab, make commands copyable and verification prominent. Do not invent prerequisites, outcomes, or safety guarantees.

## Day Discovery and Ordering

- Discover only numbered Markdown directly inside each series directory, such as `001.md` or `051.md`.
- Sort by the numeric filename, not alphabetical title.
- Do not require every number to exist. Previous/next navigation uses the nearest existing numbered day.
- Show missing day numbers as gaps or “not published” placeholders in the index; never generate fake lessons.
- Exclude `My Findings/`, images, README files, and other non-day material from the numbered sequence. Related notes may appear as a separate link.
- For titles, prefer explicit `Day N: ...` headings or optional metadata. If the heading is generic, use the series and day number rather than presenting `Solution` as the lesson title.

## How to Add a Day

Use this workflow for every new or changed day:

1. Find the next unused number in the correct series, for example `100-days-aws/051.md`.
2. Write the source using [`100-day-markdown-template.md`](../templates/100-day-markdown-template.md). Keep existing image paths valid and place new images in the series image folder.
3. Preview and check the Markdown, commands, screenshots, links, and any destructive or billable operations.
4. Build and validate locally:

   ```bash
   python3 -m pip install -r requirements-docs.txt
   python3 scripts/build_interactive_docs.py
   python3 scripts/validate_interactive_docs.py
   python3 -m http.server 4173 --directory interactive-docs
   ```

5. Open `http://localhost:4173`, find the new day, and verify its source link, images, previous/next navigation, and interactive step points.
6. Commit the Markdown lesson and image assets. The pull-request workflow rebuilds and validates the site; merging to `main` deploys it if GitHub Pages is configured for GitHub Actions.

The generated `interactive-docs/` directory is ignored by Git; CI creates the published artifact directly from the Markdown sources.

## Future Automatic Update

The finished workflow should be:

```text
Add or edit NNN.md
  -> Pull request detects changed series source
  -> Build inventory and interactive day page
  -> Rebuild that series index and neighboring navigation
  -> Validate Markdown links, images, HTML, and JavaScript
  -> Publish static artifact / GitHub Pages
```

The current build is deterministic and rebuilds the complete site:

- a changed day is picked up by the repository-wide build and its collection index and numeric neighbors are regenerated;
- shared templates and assets are applied consistently to every page;
- generated output is never parsed as input;
- source Markdown is never rewritten by generation.

Incremental rebuilding is a future optimization, not a current behavior.

## Series Standards for New Content

Use the shared [`100-day-markdown-template.md`](../templates/100-day-markdown-template.md) when authoring new lessons. Existing files need not be rewritten to match it.

Recommended minimum:

- descriptive first heading;
- one-sentence objective;
- numbered steps;
- commands in fenced code blocks;
- expected verification;
- relative paths for screenshots;
- warnings for destructive, public, or billable operations;
- related-day links where appropriate.

Optional frontmatter may be introduced after the parser supports it:

```yaml
---
title: Create a Security Group
day: 51
difficulty: beginner
time: 15 minutes
category: networking
topics:
  - security-groups
  - ec2
---
```

Do not require frontmatter for legacy files. Extract from headings and content when metadata is absent.

## Agents and Skills

- **Interactive Documentation Builder agent:** receives the changed Markdown path, updates only derived pages and metadata, and validates the result.
- **Inventory role:** finds numbered day files, gaps, image references, and related notes.
- **Content role:** extracts objective, steps, commands, verification, and warnings without inventing missing facts.
- **Diagram role:** creates concise clickable important-point panels using the repository sketch style.
- **QA role:** checks images, links, navigation, keyboard accessibility, and local rendering.
- **Interactive Markdown skill:** defines the conversion and incremental update steps.
- **Interactive Sketch Diagram skill:** defines the drawing style and clickable panel behavior.

These roles support the root [agent index](../../AGENTS.md) and [skill index](../../SKILLS.md).

## Rollout

### Phase 1 — Define and Pilot · Complete

- shared authoring template and source-preserving Markdown conversion exist;
- image-rich AWS, command-oriented DevOps, and generic-heading MLOps lessons are included.

### Phase 2 — Build the Series Index · Complete

- numbered lessons, search, collection filters, manifest metadata, source links, and numeric previous/next links are generated.

### Phase 3 — Convert Existing Days · Complete

- all current Markdown in the three series is rendered without rewriting source files;
- source-relative images are copied and validated;
- findings are shown as supplemental references and excluded from day navigation.

### Phase 4 — Automate Future Additions · Complete

- build and validation run on series changes in pull requests;
- main-branch changes deploy the Pages artifact;
- local build and preview commands are documented.

## Acceptance Checklist

- [x] Numbered lessons appear in the correct collection index.
- [x] Generic lesson headings receive a useful day title.
- [x] Previous/next links follow numeric order and skip missing numbers.
- [x] Source screenshots and relative links load from generated pages.
- [x] Commands, warnings, and verification remain faithful to source Markdown.
- [x] Important points work with mouse and keyboard.
- [x] Generated local links and images are validated.
- [x] Original Markdown remains untouched and directly accessible.
