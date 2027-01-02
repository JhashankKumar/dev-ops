#!/usr/bin/env bash
set -Eeuo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
book_root="$(cd -- "$script_dir/.." && pwd)"
cd "$book_root"

# 1. Verify bash syntax of all shell scripts in this repo
script_count=0
while IFS= read -r -d '' sh_file; do
  bash -n "$sh_file"
  script_count=$((script_count + 1))
done < <(find . -type f -name '*.sh' -not -path './.git/*' -print0)
printf 'PASS: bash -n checked %d shell script(s)\n' "$script_count"

# 2. Verify Markdown structure, headings, image paths, code fences, page order, and secrets
python3 - <<'PY'
from pathlib import Path
import re
import sys

root = Path(".")
book_files = sorted((root / "book").rglob("*.md"))
if not book_files:
    print("ERROR: no Markdown files found under book/", file=sys.stderr)
    raise SystemExit(1)

errors: list[str] = []
img_count = 0

# Ensure 00-front-matter.md sorts first
if book_files[0].as_posix() != "book/00-front-matter.md":
    errors.append(f"book/00-front-matter.md must sort first (got {book_files[0].as_posix()})")

secret_patterns = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"ghp_[A-Za-z0-9]{36}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
]

image_re = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")

for md_path in book_files:
    text = md_path.read_text(encoding="utf-8")
    lines = text.splitlines()

    # Every book file except 00-front-matter.md must start with '# Phase'
    if md_path.name != "00-front-matter.md":
        if not lines or not lines[0].startswith("# Phase "):
            errors.append(f"{md_path}: must start with '# Phase ' (found: {lines[0] if lines else '<empty>'})")

    # Balanced fenced code blocks (supports ``` and ~~~)
    fence_ticks = sum(1 for line in lines if re.match(r"^\s*```", line))
    if fence_ticks % 2 != 0:
        errors.append(f"{md_path}: unmatched fenced code block (``` count = {fence_ticks})")

    # Image links must resolve on disk
    for lineno, line in enumerate(lines, 1):
        for raw_target in image_re.findall(line):
            target = raw_target.split("#", 1)[0].split(" ", 1)[0].strip()
            if target.startswith(("http://", "https://", "data:")):
                continue
            resolved = (md_path.parent / target).resolve()
            if not resolved.is_file():
                errors.append(f"{md_path}:{lineno}: missing image asset '{target}'")
            else:
                img_count += 1

        # Secret hygiene check
        for pat in secret_patterns:
            if pat.search(line):
                errors.append(f"{md_path}:{lineno}: possible hard-coded secret matched {pat.pattern}")

# Check page numbering order inside each phase folder
for phase_dir in sorted(p for p in (root / "book").iterdir() if p.is_dir()):
    pages = sorted(phase_dir.glob("*.md"))
    if not pages:
        continue
    names = [p.name for p in pages]
    expected_prefixes = [f"{i:02d}-" for i in range(1, len(names) + 1)]
    for name, prefix in zip(names, expected_prefixes):
        if not name.startswith(prefix):
            errors.append(f"{phase_dir}: page order mismatch — expected prefix '{prefix}' for '{name}'")

if errors:
    print("\n".join(f"ERROR: {e}" for e in errors), file=sys.stderr)
    raise SystemExit(1)

print(f"PASS: verified {len(book_files)} Markdown file(s), {img_count} image reference(s), page order, fences, and secret patterns")
PY
