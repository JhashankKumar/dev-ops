#!/usr/bin/env bash
set -Eeuo pipefail

book_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$book_root"

python3 - <<'PY'
from pathlib import Path
import re
import sys

root = Path(".")
errors: list[str] = []
markdown = sorted(
    path for base in (root / "phases", root / "visual-notes", root / "book")
    for path in base.rglob("*.md")
)

for path in markdown:
    text = path.read_text(encoding="utf-8")
    if path.parts[0] == "phases" and len(path.parts) == 3 and not text.startswith("# Phase "):
        errors.append(f"{path}: phase guide must start with '# Phase'")
    if path.parts[0] == "visual-notes" and not text.startswith("# Phase "):
        errors.append(f"{path}: visual note must start with '# Phase'")
    if path.parts[0] == "visual-notes":
        required_sections = (
            "Notebook-style image prompt",
            "## One-line mental model",
            "```mermaid",
            "## Core concepts",
            "## Quick comparison",
        )
        for section in required_sections:
            if section not in text:
                errors.append(f"{path}: missing visual-note requirement {section}")
        if text.find("Notebook-style image prompt") > text.find("## One-line mental model"):
            errors.append(f"{path}: notebook image prompt must appear before the mental model")
        if not re.search(r"^> \*\*Key idea:\*\*", text, re.MULTILINE):
            errors.append(f"{path}: missing boxed key-idea takeaway")
        if len(re.findall(r"!\[[^\]]*\]\([^)]*\.svg\)", text)) < 2:
            errors.append(f"{path}: at least two linked SVG diagrams are required")
        core = text.split("## Core concepts", 1)[-1]
        bullet_count = sum(1 for line in core.splitlines() if line.startswith("- "))
        if bullet_count > 10:
            errors.append(f"{path}: visual note has {bullet_count} core bullets; maximum is 10")
    if text.count("```") % 2:
        errors.append(f"{path}: unmatched fenced code block")
    for line_number, line in enumerate(text.splitlines(), 1):
        if line != line.rstrip():
            errors.append(f"{path}:{line_number}: trailing whitespace")
        for target in re.findall(r"!?\[[^\]]*\]\(([^)]+)\)", line):
            if target.startswith(("https://", "http://", "mailto:", "#")):
                continue
            target_path = target.split("#", 1)[0].split(" ", 1)[0]
            if target_path and not (path.parent / target_path).resolve().exists():
                errors.append(f"{path}:{line_number}: missing link target {target_path}")

for markdown_path in markdown:
    text = markdown_path.read_text(encoding="utf-8")
    for target in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", text):
        if target.startswith(("https://", "http://", "data:")):
            continue
        image_path = target.split("#", 1)[0].split(" ", 1)[0]
        if image_path and not (markdown_path.parent / image_path).resolve().is_file():
            errors.append(f"{markdown_path}: missing image {image_path}")

if errors:
    print("\n".join(f"ERROR: {error}" for error in errors), file=sys.stderr)
    raise SystemExit(1)
print(f"PASS: checked {len(markdown)} Markdown files, links, fences, and whitespace")
PY

while IFS= read -r -d '' script; do
  bash -n "$script"
done < <(find . -type f -name '*.sh' -not -path './.git/*' -print0)

python3 - <<'PY'
from pathlib import Path
import re
import sys

roots = [Path("phases"), Path("scripts"), Path(".github")]
files = [path for root in roots if root.exists() for path in root.rglob("*") if path.is_file()]
secret_patterns = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"(?i)(?:password|secret|token)\s*[:=]\s*['\"]?(?:example|changeme|replace_me|your[_-])"),
]
errors = []
for path in files:
    if path.suffix not in {".md", ".py", ".sh", ".tf", ".yaml", ".yml", ".json", ".toml"}:
        continue
    text = path.read_text(encoding="utf-8", errors="replace")
    for number, line in enumerate(text.splitlines(), 1):
        if any(pattern.search(line) for pattern in secret_patterns):
            errors.append(f"{path}:{number}: possible hard-coded credential or placeholder secret")
if errors:
    print("\n".join(f"ERROR: {error}" for error in errors), file=sys.stderr)
    raise SystemExit(1)
print(f"PASS: secret-pattern scan of {len(files)} source files")
PY
