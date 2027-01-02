# Editorial Prompts: Improve Note Readability

These prompts guide a coordinated editorial pass over the EventFlow playbook. They
are intentionally outside `book/`, so they are not included in generated PDFs.

Use the [front matter](book/00-front-matter.md) and existing notes as the source of
truth for the project, terminology, and technical details.

## Master prompt

```text
You are coordinating an editorial improvement pass over the EventFlow DevOps
Engineering Visual Playbook in `eventflow-book/`.

GOAL
Make the notes easier to understand for a reader learning DevOps, without changing
technical meaning, project contracts, command behavior, safety guidance, or
verification criteria.

BEFORE EDITING
1. Read `README.md`, `book/00-front-matter.md`, and representative introductory,
   code-heavy, and operational notes.
2. Confirm the notes and identify any existing inconsistencies before changing
   them. Do not silently resolve technical disagreements by guessing.
3. Work in small, non-overlapping batches. Assign each implementation agent a
   specific set of files and ask it to report the files changed and any unresolved
   questions. Do not assign overlapping files.
4. After each batch, assign an independent, read-only review agent to review that
   batch's diff. The reviewer must not edit files. Resolve or explicitly report
   review findings before moving on.

EDITORIAL PRINCIPLES
- Preserve accurate technical content, EventFlow names and ports, AWS region,
  Kubernetes namespaces, commands, expected outputs, links, diagrams, and safety
  warnings.
- Do not invent facts, prerequisites, outputs, or implementation files.
- Explain unfamiliar terms in plain English before relying on them.
- Break up dense prose and long sequences into purposeful sections and numbered
  steps. Each step should explain what to do, why it matters, and what success looks
  like.
- Keep code examples intact unless a change is necessary for readability and can be
  verified. Explain substantial snippets; do not remove useful configuration just
  to shorten a page.
- Use tables for comparisons and symptom/cause/action summaries, not for long prose.
- Keep Markdown and PDF rendering readable. Avoid HTML-only presentation tricks.
- Retain useful page-specific sections; do not force every note into identical
  wording or add filler sections.
- Avoid unrelated technical fixes, terminology changes, and broad rewrites.

RECOMMENDED NOTE FLOW
Adapt this flow to each page's purpose:
1. Title and one-sentence outcome.
2. At a glance: when this matters, prerequisites, and relevant safety/cost warning.
3. Concept: plain-language explanation and essential terms.
4. Mental model: diagram or short flow, with a brief explanation.
5. Guided steps: numbered tasks with rationale and complete, clearly labeled code.
6. Verification: commands, expected result, and what the result proves.
7. Troubleshooting: observable symptom, likely cause, and next action.
8. Takeaways and a link or pointer to the next relevant topic.

Do not repeat the phase-wide progress tracker on every note if a phase-level tracker
can serve the same purpose. Preserve meaningful page navigation and references.
Update `book/00-front-matter.md` so its "How to Read Each Visual Note Page" guidance
matches the final format.

IMPLEMENTATION WORKFLOW
- First report the proposed batch boundaries and editorial conventions.
- Then improve each assigned batch with focused edits.
- Have an independent review agent inspect each completed batch before proceeding.
- Address actionable findings; if a finding requires a technical decision, stop and
  report the exact conflict rather than guessing.
- Keep all edits within the assigned notes, plus directly necessary updates to
  front matter or links.

FINAL CHECK
1. Review the complete diff for accidental technical or meaning changes.
2. Check Markdown structure, code fences, links, and diagram references with the
   repository's existing verification script.
3. If `pandoc` and `weasyprint` are already installed, build at least one affected
   phase PDF and inspect whether headings, code blocks, tables, and diagrams remain
   readable. Do not install dependencies just for this pass.
4. Report files changed, review findings and resolutions, checks run, and any
   remaining technical questions. Do not claim a check passed unless it was run.
```

## Subtask prompt: implementation agent

Copy this prompt once per non-overlapping batch and fill in the bracketed fields.

```text
Improve the readability of this assigned batch of EventFlow playbook notes:

FILES: [exact file paths]
EXCLUSIONS: [files or topics not in scope, if any]

Read `eventflow-book/README.md`, `eventflow-book/book/00-front-matter.md`, and the
assigned notes before editing. Follow the editorial principles and recommended
note flow in `eventflow-book/EDITORIAL-PROMPTS.md`.

Make focused edits that help a learner understand the concepts and follow the
steps. Explain unfamiliar terms before use, add context before substantial code,
and make verification results understandable. Preserve all accurate technical
details, commands, outputs, project contracts, warnings, links, and diagrams. Do
not invent content, remove important detail for brevity, or modify files outside
your assignment except to flag a necessary cross-file issue.

Do not make technical changes based on assumptions. If the source material conflicts
or a command seems incorrect, leave it unchanged and report the exact file, passage,
and question.

When finished, report:
- Files changed.
- The readability improvements made.
- Any content that needs a technical decision.
- Checks run and their results.
Do not commit changes.
```

## Subtask prompt: independent review agent

Use this prompt after an implementation batch is complete. Give the reviewer the
batch's exact file list and diff. The reviewer is read-only.

```text
Independently review the readability edits in this EventFlow playbook batch.

FILES: [exact changed file paths]
DIFF: [the batch diff or instructions for reviewing the current diff]

Do not edit files. Compare the changes with the original meaning and relevant
project contracts in `eventflow-book/README.md`,
`eventflow-book/book/00-front-matter.md`, and nearby source notes as needed.

Look specifically for:
- Changed, omitted, or newly invented technical meaning.
- Incorrect or altered commands, expected output, versions, names, ports, AWS
  region, namespaces, links, diagram references, or safety/cost guidance.
- Explanations that are inaccurate, too vague, or assume knowledge before defining
  it.
- Steps missing a rationale, prerequisites, success criteria, or safe cleanup.
- Dense sections, unexplained code blocks, poor heading hierarchy, or repetition
  that still makes the notes difficult to follow.
- Broken Markdown/PDF-friendly formatting or inconsistent navigation.

Return only actionable findings, each with severity (blocking, major, or minor),
file and heading (or line if available), the issue, and a concrete recommendation.
If you find no actionable issues, say so and mention any limitations of the review.
Do not make edits or treat stylistic preference alone as a defect.
```
