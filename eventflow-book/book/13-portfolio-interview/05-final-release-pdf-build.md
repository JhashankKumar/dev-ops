# Phase 13 • Page 13.5 — Final Release Audit & PDF Build (`v1.0.0`)

> **Goal:** Run the full EventFlow Visual Playbook verification suite, compile both the standard and ruled-notebook PDF editions, verify CI release artifacts, and tag the repository `v1.0.0`.

This page is a release procedure: it separates local quality checks and PDF generation from the later, externally visible Git release actions. A successful local build is evidence about the files and tools on this machine; it does not by itself prove that CI artifacts are ready or that publication is approved.

---

## Mental Model / Visual Diagram

```text
All 13 Phases Complete ──▶ scripts/verify_book.sh ──▶ scripts/build_pdf.sh ──▶ Release Artifacts
                           (bash -n, fences, SVGs,     ├─ eventflow-playbook.pdf
                            order, secret scan)        └─ eventflow-notebook.pdf
                                                               │
                                                               ▼
                                                        git tag -a v1.0.0
```

| Release Artifact | Stylesheet | Target Reader | Output Path |
| --- | --- | --- | --- |
| Standard Playbook PDF | `styles/book.css` | Desktop reference, engineers, hiring managers | `dist/eventflow-playbook.pdf` |
| Ruled-Notebook PDF | `styles/notebook.css` | Tablet annotation, study/print edition | `dist/eventflow-notebook.pdf` |
| Verification Report | `scripts/verify_book.sh` | CI quality & secret-hygiene gate | stdout (`PASS`) |

Follow the flow from left to right. The verification and build steps should finish before reviewing release artifacts; create and publish the tag only after the release checks have passed and the release is authorized.

---

## Hands-On Implementation

### 1. Run Pre-Release Structural, SVG & Secret Verification

Run the repository's structural check first, then parse every diagram as XML. These checks cover different failure types: the script validates book structure and hygiene, while the Python snippet checks SVG syntax.

```bash
cd eventflow-book
bash scripts/verify_book.sh

# Validate every SVG parses cleanly as strict XML
python3 - <<'PY'
from pathlib import Path
import xml.etree.ElementTree as ET

svgs = sorted(Path("assets/diagrams").rglob("*.svg"))
errors = []
for svg in svgs:
    try:
        ET.parse(svg)
    except ET.ParseError as exc:
        errors.append(f"{svg}: {exc}")

if errors:
    raise SystemExit("\n".join(errors))
print(f"PASS: parsed {len(svgs)} SVG diagram(s) as valid XML")
PY
```

### 2. Confirm Every SVG Asset Is Referenced in the Book

This check catches diagram files that exist in the asset directory but are not mentioned in book Markdown. A passing result means every SVG filename was found in the book text; it does not visually validate how a diagram renders.

```bash
python3 - <<'PY'
from pathlib import Path

all_md = "\n".join(p.read_text(encoding="utf-8") for p in Path("book").rglob("*.md"))
unreferenced = []
for svg in sorted(Path("assets/diagrams").rglob("*.svg")):
    if svg.name not in all_md:
        unreferenced.append(str(svg))

if unreferenced:
    print("UNREFERENCED SVGs:", *unreferenced, sep="\n  - ")
    raise SystemExit(1)
print("PASS: every SVG diagram is embedded in at least one book page")
PY
```

### 3. Build Both Standard & Ruled-Notebook PDF Editions

Build from the `eventflow-book` directory after the checks above. Then confirm that the generated files exist and inspect their sizes; visual inspection is a separate required check because file existence alone cannot show whether layout is readable.

```bash
bash scripts/build_pdf.sh
ls -lh dist/*.pdf
```

*(If building one theme explicitly with Pandoc + WeasyPrint, confirm `styles/book.css` produces `dist/eventflow-playbook.pdf` and `styles/notebook.css` produces `dist/eventflow-notebook.pdf`.)*

### 4. CI Artifact Release Checklist (`.github/workflows/release-book.yml` Check)

Use this checklist to compare local results with what the release workflow is expected to publish. In particular, spot-check both PDF themes rather than treating a successful command exit as proof of readable pages.

Verify before pushing the release tag:

- [ ] `scripts/verify_book.sh` exits `0` with zero missing images and zero secret matches
- [ ] All SVG diagrams parse cleanly under strict XML (`&amp;`, `&lt;`, `&gt;` escaped)
- [ ] Both `dist/eventflow-playbook.pdf` and `dist/eventflow-notebook.pdf` exist and are non-empty (`> 100 KB`)
- [ ] Cover page, Table of Contents, page breaks, code blocks, and SVG diagrams visually spot-checked in both PDFs
- [ ] Consistency lock verified: `EventFlow`, `us-east-1`, `eventflow-dev/staging/prod`, ports `:3000/:4000/:5000/:5432/:6379`
- [ ] Working tree is clean (`git status` shows no stray temp files or `.env` files)

### 5. Commit, Tag `v1.0.0`, and Publish Release

**Release gate:** the commands below modify Git history, create a version tag, and push to `origin`. Run them only after review and release approval, with the intended branch and remote confirmed. They are shown as the final publication procedure and are not part of an editorial verification run.

```bash
git status
git add book/ assets/
git commit -m "chore(release): finalize EventFlow Visual Playbook v1.0.0 (Phases 01-13)"
git tag -a v1.0.0 -m "EventFlow Visual Playbook v1.0.0 — complete Phases 01 through 13"
git push origin main --tags
```

---

## Verification Checklist

Use these commands for the final local check. Compare the actual output with the expected example below; if a command fails or output differs, investigate before publishing rather than assuming the release is ready.

```bash
bash scripts/verify_book.sh
ls -lh dist/
git tag -l v1.0.0
```

**Expected output:**

```text
PASS: bash -n checked 2 shell script(s)
PASS: verified 66 Markdown file(s), 26+ image reference(s), page order, fences, and secret patterns
PASS: parsed all SVG diagram(s) as valid XML
eventflow-notebook.pdf
eventflow-playbook.pdf
v1.0.0
```

---

## Production Gotchas

Treat these as release blockers: validate diagrams before compilation, keep generated binaries out of routine source changes, and do not create the release tag until verification and visual review are complete.

1. **Unescaped `&` breaking SVG rendering inside WeasyPrint/browsers.**
   - *Symptom:* One diagram displays a blank box or XML parse error in the exported PDF (`not well-formed (invalid token)`).
   - *Fix:* Run the `xml.etree.ElementTree` check above before every PDF build; replace raw `&` with `&amp;`, `<` with `&lt;`, and `>` with `&gt;` inside SVG `<text>` nodes.
2. **Checking generated PDF binaries into Git on every edit.**
   - *Symptom:* Repo balloons to hundreds of megabytes after a few revisions.
   - *Fix:* Keep `dist/*.pdf` gitignored and publish compiled PDFs as GitHub Release artifacts triggered on `v*` tags.
3. **Shipping a release tag without running `verify_book.sh` first.**
   - *Symptom:* Broken relative image link or unmatched code fence ships in `v1.0.0`.
   - *Fix:* Always run `verify_book.sh` + strict XML SVG check + visual PDF spot-check *before* `git tag -a v1.0.0`.

## Takeaways

- Verify structure, SVG XML, references, builds, and rendered PDFs as distinct checks.
- Keep generated PDFs out of source control and inspect both editions before release.
- Treat commit, tag, and push as publication actions that require an approved, verified release.
