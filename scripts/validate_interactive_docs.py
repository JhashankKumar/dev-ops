#!/usr/bin/env python3
"""Validate generated pages, navigation links, source files, and image assets."""

from __future__ import annotations

from html.parser import HTMLParser
import json
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "interactive-docs"
MARKER = ".generated-by-interactive-docs"


class LinkCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for key, value in attrs:
            if key == "id" and value:
                self.ids.add(value)
            if key in {"href", "src", "poster"} and value:
                self.links.append((key, value))


def validate() -> list[str]:
    errors: list[str] = []
    if not (SITE / MARKER).is_file():
        return [f"Missing generated-site marker: {SITE / MARKER}"]
    manifest_path = SITE / "manifest.json"
    if not manifest_path.is_file():
        return [f"Missing manifest: {manifest_path}"]
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        return [f"Invalid manifest JSON: {error}"]

    documents = manifest.get("documents", [])
    seen_pages: set[str] = set()
    for document in documents:
        page_rel = document.get("page", "")
        source_rel = document.get("source", "")
        if not page_rel or page_rel in seen_pages:
            errors.append(f"Missing or duplicate page path: {page_rel!r}")
            continue
        seen_pages.add(page_rel)
        if not (SITE / page_rel).is_file():
            errors.append(f"Missing generated lesson: {page_rel}")
        if not (SITE / "source" / source_rel).is_file():
            errors.append(f"Missing source Markdown copy: {source_rel}")

    html_files = sorted(SITE.rglob("*.html"))
    for page in html_files:
        parser = LinkCollector()
        try:
            text = page.read_text(encoding="utf-8")
            parser.feed(text)
            parser.close()
        except (OSError, UnicodeDecodeError) as error:
            errors.append(f"Could not read HTML {page.relative_to(SITE)}: {error}")
            continue
        for attribute, link in parser.links:
            parts = urlsplit(link)
            if parts.scheme or parts.netloc or not parts.path:
                continue
            target = (page.parent / unquote(parts.path)).resolve()
            try:
                target.relative_to(SITE.resolve())
            except ValueError:
                errors.append(f"Link escapes generated site: {page.relative_to(SITE)} -> {link}")
                continue
            if not target.exists():
                errors.append(f"Broken {attribute} in {page.relative_to(SITE)} -> {link}")
                continue
            if parts.fragment and target.suffix == ".html":
                target_parser = LinkCollector()
                try:
                    target_parser.feed(target.read_text(encoding="utf-8"))
                    target_parser.close()
                    if parts.fragment not in target_parser.ids:
                        errors.append(
                            f"Broken fragment in {page.relative_to(SITE)} -> {link}"
                        )
                except OSError as error:
                    errors.append(f"Could not read fragment target {target}: {error}")

    javascript = SITE / "assets" / "site.js"
    node = shutil.which("node")
    if node and javascript.is_file():
        result = subprocess.run([node, "--check", str(javascript)], text=True, capture_output=True)
        if result.returncode:
            errors.append(f"JavaScript syntax error: {result.stderr.strip()}")

    warnings = manifest.get("warnings", [])
    errors.extend(f"Source warning: {warning}" for warning in warnings)
    return errors


def main() -> int:
    errors = validate()
    if errors:
        print(f"Validation failed with {len(errors)} issue(s):")
        for error in errors:
            print(f"- {error}")
        return 1
    manifest = json.loads((SITE / "manifest.json").read_text(encoding="utf-8"))
    print(
        f"Validated {len(manifest['documents'])} lessons, "
        f"{len(manifest['collections'])} collections, and all local HTML, image, and source links."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
