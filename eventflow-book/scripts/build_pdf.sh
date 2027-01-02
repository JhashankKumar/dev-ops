#!/usr/bin/env bash
set -Eeuo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
book_root="$(cd -- "$script_dir/.." && pwd)"
phase=""
theme="book"

usage() {
  cat <<'USAGE'
Usage: ./scripts/build_pdf.sh [--phase NN] [--theme book|notebook]

Modes:
  ./scripts/build_pdf.sh                  -> dist/devops-playbook.pdf
  ./scripts/build_pdf.sh --phase 04       -> dist/devops-playbook-phase-04.pdf
  ./scripts/build_pdf.sh --theme notebook -> dist/devops-playbook-notebook.pdf
USAGE
}

while (($#)); do
  case "$1" in
    --phase)
      (($# >= 2)) || { usage >&2; exit 2; }
      phase="$2"
      shift 2
      ;;
    --theme)
      (($# >= 2)) || { usage >&2; exit 2; }
      theme="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      printf 'ERROR: unknown argument: %s\n' "$1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ -n "$phase" && ! "$phase" =~ ^(0[1-9]|1[0-3])$ ]]; then
  printf 'ERROR: --phase must be 01 through 13 (got %s)\n' "$phase" >&2
  exit 2
fi

if [[ "$theme" != "book" && "$theme" != "notebook" ]]; then
  printf 'ERROR: --theme must be "book" or "notebook" (got %s)\n' "$theme" >&2
  exit 2
fi

for tool in pandoc weasyprint; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    printf 'ERROR: required tool not found: %s\n' "$tool" >&2
    exit 127
  fi
done

style="$book_root/styles/$theme.css"
if [[ ! -f "$style" ]]; then
  printf 'ERROR: missing stylesheet: %s\n' "$style" >&2
  exit 1
fi

mapfile -t markdown_files < <(
  cd "$book_root"
  if [[ -n "$phase" ]]; then
    find book -maxdepth 2 -type f -path "book/${phase}-*/*.md" | sort
  else
    find book -type f -name '*.md' | sort
  fi
)

if ((${#markdown_files[@]} == 0)); then
  printf 'ERROR: no Markdown files found for phase=%s\n' "${phase:-all}" >&2
  exit 1
fi

mkdir -p "$book_root/dist"
if [[ -n "$phase" ]]; then
  if [[ "$theme" == "notebook" ]]; then
    output="$book_root/dist/devops-playbook-phase-${phase}-notebook.pdf"
  else
    output="$book_root/dist/devops-playbook-phase-${phase}.pdf"
  fi
elif [[ "$theme" == "notebook" ]]; then
  output="$book_root/dist/devops-playbook-notebook.pdf"
else
  output="$book_root/dist/devops-playbook.pdf"
fi

# Build from book_root so relative paths in book/XX-phase/YY-topic.md resolve cleanly
# when combined with --resource-path=".:book:assets".
(
  cd "$book_root"
  pandoc \
    --from=gfm \
    --standalone \
    --toc \
    --toc-depth=2 \
    --resource-path=".:book:assets" \
    --css="$style" \
    --pdf-engine=weasyprint \
    "${markdown_files[@]}" \
    --output="$output"
)

printf 'Created %s (%d source files, theme=%s)\n' "$output" "${#markdown_files[@]}" "$theme"
