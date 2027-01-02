---
name: interactive-sketch-diagram
description: Create interactive hand-drawn whiteboard diagrams for DevOps and technical documentation using the repository sketch style. Use for architecture diagrams, 3-panel learning concepts, labs, pipelines, and important-point visualizations.
compatibility: Use the existing SKETCH-DIAGRAM-SKILL.md visual rules and generate SVG or static HTML.
---

# Interactive Sketch Diagram

Read `skills/SKETCH-DIAGRAM-SKILL.md` before generating a diagram. Preserve the visual DNA:

- off-white or white canvas;
- loose dashed borders;
- rough felt-tip and fine-liner lines;
- sparse lavender, mint, blue, amber, and coral accents;
- casual hand-printed lettering;
- ample whitespace;
- organic arrows with action micro-captions;
- concise takeaway notes.

## Layout

Use 2–4 panels:

1. core anchor;
2. beginner or scenario model;
3. hands-on or intermediate sequence;
4. production, security, failure, or recovery view.

For a small topic, use three panels. For a large architecture, use 2–4 clearly named stages rather than one dense diagram.

## Interaction

Make important points clickable:

- hover reveals a hint or highlight;
- click opens a detail drawer;
- keyboard focus activates the same detail;
- previous/next links remain usable on small screens;
- a zoom control is optional rather than required.

## Visual Vocabulary

Use familiar sketches:

- user or actor;
- terminal or browser;
- service box;
- pipe or queue;
- database drum;
- dashed domain boundary;
- shield or guard;
- alert and recovery loop.

Do not use gradients, stock illustrations, dense paragraphs, or every available icon.

## Output

Generate:

- `architecture.svg` for a static crisp view;
- `interactive.html` for panel details and navigation;
- `diagram_prompt.txt` for reproducible image generation;
- source Markdown link in the interactive page.
