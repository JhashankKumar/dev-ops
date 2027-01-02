# Software Development Lifecycle

## Plain-English Understanding

Trace an idea through plan, code, build, test, release, deploy, operate, and monitor.

**Why it matters:** It turns infrastructure and software delivery from a person-dependent activity into a repeatable system that can be tested, observed, and recovered.

## Beginner

- Core mental model: Trace an idea through plan, code, build, test, release, deploy, operate, and monitor.
- Required vocabulary: define the main entities, boundaries, inputs, outputs, and failure modes.
- Success criterion: use the concept in a small local or low-cost lab without production access.

## Intermediate

- Build on the beginner model: Compare trunk-based development with GitFlow and promote one immutable artifact.
- Required practice: automate the setup, add verification, and document rollback or cleanup.
- Success criterion: explain trade-offs and demonstrate the result in a repeatable script or manifest.

## Advanced

- Production perspective: Use progressive delivery, feature flags, and automated rollback gates.
- Required practice: consider security, reliability, cost, observability, and team ownership.
- Success criterion: identify at least one failure mode and design a control or fallback.

## Hands-On Lab

**Goal:** Map one feature change across environments and delivery stages.

1. Create a dedicated lab folder and read all existing files before changing them.
2. Write down the expected state, success check, and cleanup command.
3. Implement the smallest runnable example.
4. Run it from a clean state.
5. Intentionally break one input or dependency and record the symptom.
6. Repair the lab and document the troubleshooting steps.

### Verification

- Capture the command that proves success.
- Capture the command that proves failure is detected.
- Export the result to `lab/evidence.txt` or a screenshot.
- Destroy or stop resources before moving to the next lab.

### Cleanup

Remove temporary files and cloud resources. Confirm there are no running services or unexpected costs.

## Architectural Decisions

- What problem does this solve?
- What alternatives were considered?
- What is the simplest solution that is safe enough?
- Where is state stored?
- Who owns it?
- How does it recover?

## Production Pitfalls

- Missing verification or health checks
- Hard-coded secrets or credentials
- Manual-only setup that cannot be reproduced
- No rollback or cleanup plan
- No logs or telemetry
- Scaling before observing baseline behavior

## Interview Questions

1. Explain software development lifecycle without using tool brand names.
2. What is the simplest beginner-level mental model?
3. Which failure would you detect first?
4. How would you test a change safely?
5. What trade-off becomes important in production?

## Diagram Plan

- Editable whiteboard diagram: [`architecture.svg`](./architecture.svg)
- Image-generation prompt: [`diagram_prompt.txt`](./diagram_prompt.txt)

## Evidence to Commit

- Notes of commands and outcomes
- Runnable lab files
- One screenshot or terminal transcript
- Architecture or troubleshooting diagram
- Lessons learned
