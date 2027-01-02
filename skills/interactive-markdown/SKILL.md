---
name: interactive-markdown
description: Convert Markdown lessons, labs, guides, and challenge files into accessible searchable interactive pages. Use for repository documentation transformation, static learning sites, Markdown roadmaps, and generated HTML indexes.
compatibility: Requires local file access and a static HTTP server for preview.
---

# Interactive Markdown

Transform Markdown into a derived interactive learning view. Preserve the original Markdown.

## Start

1. Read `docs/plans/interactive-documentation-strategy.md`.
2. Inventory requested Markdown files.
3. Parse headings, lists, code blocks, tables, screenshots, and links.
4. Create or update `manifest.json`.
5. Choose the most specific template.

For numbered AWS, DevOps, or MLOps lessons, first read `docs/plans/100-days-interactive-plan.md`. Keep numbered Markdown as the source, sort by the numeric filename, and resolve screenshots relative to that source file.

## Template Selection

- numbered day or ticket -> `learning-day`;
- command or Linux chapter -> `command-guide`;
- architecture or system flow -> `architecture`;
- Terraform, Docker, Kubernetes, or CI/CD lab -> `hands-on-lab`;
- small concept or module topic -> `three-panel`.

## Important-Point Extraction

Prefer content that answers:

- what is the objective;
- what prerequisites are needed;
- what is the ordered sequence;
- what should move or change;
- how success is verified;
- how failures are diagnosed;
- what production controls apply;
- what the learner should remember.

Do not invent facts that are not supported by source Markdown.

## Page Requirements

Every generated page should include:

- title and source collection;
- source Markdown link;
- searchable or navigable important points;
- code and screenshot preservation;
- previous/next navigation for ordered collections;
- breadcrumb or collection link;
- visible keyboard focus;
- responsive panel layout;
- printer-friendly fallback.

## Output

Use:

```text
interactive-docs/
  manifest.json
  index.html
  collections/
    <collection>/
      index.html
      pages/
        <page>.html
  source/
    <collection>/
      <original markdown and assets>
```

Run `python3 scripts/build_interactive_docs.py` to rebuild this derived output and manifest; do not hand-edit generated files. Source Markdown and referenced assets are preserved in the generated `source/` tree.

## Validation

Before completion:

- verify every source Markdown path;
- verify every relative image;
- check HTML and JavaScript syntax;
- serve the site locally and return HTTP 200 for index and sample pages;
- confirm no source Markdown was overwritten;
- report skipped or ambiguous pages.

## Updating a 100-Days Collection

When a numbered day is added, changed, renamed, or removed:

1. Re-scan the source collections and identify actual numeric day files.
2. Run the repository builder to regenerate the site, collection indexes, and navigation.
3. Verify previous/next links for the changed day and its neighbors.
4. Keep missing day numbers as gaps; never invent placeholder lesson content.
5. Exclude `My Findings/` from day ordering, but link related notes when appropriate.
6. Check every screenshot and relative link from the Markdown source.
7. Leave all source Markdown untouched.

Use `docs/templates/100-day-markdown-template.md` when authoring a new lesson. Run `python3 scripts/build_interactive_docs.py` and `python3 scripts/validate_interactive_docs.py` to refresh and verify the generated site. Lessons without headings can use top-level list items as clickable step navigation. The pull-request workflow builds and validates learning-content changes; merging to `main` publishes through GitHub Pages when configured.
