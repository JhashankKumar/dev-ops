# Repository Agents

This repository uses specialized agents for converting Markdown into interactive learning experiences. Plans and templates live under [`docs/`](./docs/README.md).

## Interactive Documentation Agent

Use [`agents/interactive-doc-builder.agent.md`](./agents/interactive-doc-builder.agent.md) for repository-wide Markdown transformation.

Responsibilities:

1. inventory Markdown and assets;
2. preserve source content;
3. extract important learning points;
4. choose a presentation template;
5. generate searchable HTML and diagram panels;
6. validate links, images, HTML, JavaScript, and navigation.

## Supporting Roles

- **Inventory agent:** reads files and creates `manifest.json`.
- **Content agent:** extracts objectives, prerequisites, steps, verification, pitfalls, and takeaways.
- **Diagram agent:** applies the sketch-diagram aesthetic and important-point annotations.
- **QA agent:** checks every source link and generated page.

Do not create a replacement Markdown version. Generated pages are derived views of source Markdown.
