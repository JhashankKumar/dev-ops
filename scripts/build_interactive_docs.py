#!/usr/bin/env python3
"""Build a searchable static learning site from the repository's Markdown."""

from __future__ import annotations

import argparse
import html
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import unicodedata
from urllib.parse import quote, unquote, urlsplit, urlunsplit

from markdown_it import MarkdownIt


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "interactive-docs"
MARKER = ".generated-by-interactive-docs"
IGNORED_NAMES = {".git", ".venv", "node_modules", "__pycache__", "dist"}
GENERIC_TITLES = {"solution", "readme", "index", "notes", "documentation"}

COLLECTIONS = [
    {
        "slug": "100-days-aws",
        "title": "100 Days of AWS",
        "description": "AWS console and infrastructure challenges, with screenshots and verification.",
        "roots": ["100-days-aws"],
        "day_series": True,
    },
    {
        "slug": "100-days-dev-ops",
        "title": "100 Days of DevOps",
        "description": "Linux, Git, networking, automation, and operations challenges.",
        "roots": ["100-days-dev-ops"],
        "day_series": True,
    },
    {
        "slug": "100-days-ml-ops",
        "title": "100 Days of MLOps",
        "description": "Hands-on machine learning operations, automation, and pipeline lessons.",
        "roots": ["100-days-ml-ops"],
        "day_series": True,
    },
    {
        "slug": "eventflow-book",
        "title": "EventFlow DevOps Playbook",
        "description": "A connected project journey from foundations through Kubernetes and reliability.",
        "roots": ["eventflow-book"],
    },
    {
        "slug": "dev-ops-book",
        "title": "Standalone DevOps Labs",
        "description": "Archived but runnable infrastructure and application labs.",
        "roots": ["dev-ops-book"],
    },
    {
        "slug": "kode-kloud-practice",
        "title": "Kode Kloud Practice",
        "description": "Short practice tasks and operational notes.",
        "roots": ["kode kloud practice"],
    },
    {
        "slug": "ultimate-linux-guide",
        "title": "Ultimate Linux Guide",
        "description": "Linux fundamentals, administration, storage, monitoring, and networking.",
        "roots": ["ultimate-linux-guide"],
    },
    {
        "slug": "devops-2027-roadmap",
        "title": "DevOps 2027 Roadmap",
        "description": "A beginner-to-advanced DevOps curriculum with interactive concept diagrams.",
        "roots": ["devops-2027-roadmap"],
    },
    {
        "slug": "devops-roadmaps",
        "title": "DevOps Roadmaps",
        "description": "Long-term mastery and absolute-beginner study plans.",
        "roots": ["skills"],
        "files": [
            "skills/devops_2027_mastery_roadmap_visual_blueprint.md",
            "skills/devops_absolute_beginner_hands_on_roadmap.md",
        ],
    },
]


def natural_key(value: str) -> list[object]:
    return [
        (0, int(part)) if part.isdigit() else (1, part.casefold())
        for part in re.split(r"(\d+)", value)
    ]


def slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalized.casefold()).strip("-")
    return slug or "document"


def plain_text(value: str) -> str:
    value = re.sub(r"<[^>]*>", "", value)
    value = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", value)
    value = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", value)
    value = re.sub(r"`{1,3}", "", value)
    value = re.sub(r"[*_~>#]", "", value)
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def split_frontmatter(source: str) -> tuple[dict[str, str], str]:
    match = re.match(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)", source, re.S)
    if not match:
        return {}, source
    metadata: dict[str, str] = {}
    for line in match.group(1).splitlines():
        key_value = re.match(r"^\s*([a-zA-Z0-9_-]+)\s*:\s*(.*?)\s*$", line)
        if key_value:
            metadata[key_value.group(1).casefold()] = key_value.group(2).strip("\"'")
    return metadata, source[match.end() :]


def markdown_tokens(source: str, markdown: MarkdownIt) -> list:
    return markdown.parse(source)


def remove_source_title(tokens: list) -> list:
    if len(tokens) >= 3 and tokens[0].type == "heading_open" and tokens[0].tag == "h1":
        return tokens[3:]
    return tokens


def token_headings(tokens: list) -> list[dict[str, str]]:
    headings: list[dict[str, str]] = []
    used_ids: set[str] = set()
    for index, token in enumerate(tokens):
        if token.type != "heading_open":
            continue
        inline = tokens[index + 1]
        title = plain_text(inline.content)
        anchor = slugify(title)
        base, suffix = anchor, 2
        while anchor in used_ids:
            anchor = f"{base}-{suffix}"
            suffix += 1
        used_ids.add(anchor)
        headings.append({"title": title, "id": anchor, "level": token.tag})
    return headings


def first_paragraph(tokens: list) -> str:
    for index, token in enumerate(tokens):
        if token.type == "paragraph_open" and index + 1 < len(tokens):
            inline = tokens[index + 1]
            if inline.type == "inline":
                text = plain_text(inline.content)
                if text and not re.match(r"^(?:difficulty|time|category)\s*:", text, re.I):
                    return text
    for token in tokens:
        if token.type == "inline":
            text = plain_text(token.content)
            if text:
                return text
    return ""


def top_level_list_points(tokens: list) -> list[dict[str, str]]:
    points: list[dict[str, str]] = []
    list_depth = 0
    current: dict[str, str] | None = None
    for token in tokens:
        if token.type in {"bullet_list_open", "ordered_list_open"}:
            list_depth += 1
        elif token.type in {"bullet_list_close", "ordered_list_close"}:
            list_depth = max(0, list_depth - 1)
        elif token.type == "list_item_open" and list_depth == 1:
            current = {"title": "", "id": f"step-{len(points) + 1}"}
        elif token.type == "inline" and current is not None and not current["title"]:
            current["title"] = plain_text(token.content)[:180]
        elif token.type == "list_item_close" and list_depth == 1 and current is not None:
            if current["title"]:
                points.append(current)
            current = None
    return points


def infer_title(
    source_path: Path,
    relative_path: Path,
    collection: dict,
    metadata: dict[str, str],
    tokens: list,
) -> str:
    if metadata.get("title"):
        return metadata["title"]

    headings = [
        plain_text(tokens[index + 1].content)
        for index, token in enumerate(tokens[:-1])
        if token.type == "heading_open"
    ]
    title = headings[0] if headings else ""
    if title.casefold() in GENERIC_TITLES or not title:
        title = next(
            (
                heading
                for heading in headings[1:]
                if heading.casefold() not in {"steps", "follow the steps below", "contents"}
                and not re.match(r"^\d+(?:\.\d+)*[.)]?\s", heading)
            ),
            "",
        )
    if title:
        return title

    first_line = first_paragraph(tokens)
    if collection.get("day_series") and first_line:
        task_match = re.search(
            r"\bthis task you\s+(?:should\s+)?(.+?)(?:\s+[—–-]\s+|[.;]|$)",
            first_line,
            re.I,
        )
        if task_match and relative_path.parent == Path(".") and relative_path.stem.isdigit():
            task = task_match.group(1).strip()
            task = re.sub(r"^(?:need to|have to|must)\s+", "", task, flags=re.I)
            if len(task) > 64:
                task = task[:61].rsplit(" ", 1)[0].rstrip(" ,:;") + "…"
            return f"Day {int(relative_path.stem):03d} — {task[0].upper() + task[1:]}"
        first_line = re.split(r"(?<=[.!?])\s", first_line, maxsplit=1)[0]
        if len(first_line) > 72:
            first_line = first_line[:69].rsplit(" ", 1)[0].rstrip(" ,:;") + "…"
        if relative_path.parent == Path(".") and relative_path.stem.isdigit():
            return f"Day {int(relative_path.stem):03d} — {first_line}"
        return first_line

    if collection.get("day_series") and relative_path.parent == Path(".") and relative_path.stem.isdigit():
        return f"Day {int(relative_path.stem):03d} — {collection['title'].removeprefix('100 Days of ')} task"
    return source_path.stem.replace("-", " ").replace("_", " ").title()


def infer_template(collection: dict, relative_path: Path) -> str:
    if collection.get("day_series"):
        return "learning-day" if relative_path.parent == Path(".") and relative_path.stem.isdigit() else "reference"
    if collection["slug"] == "ultimate-linux-guide":
        return "command-guide"
    if collection["slug"] == "eventflow-book":
        return "architecture"
    if collection["slug"] == "devops-2027-roadmap":
        return "three-panel"
    if collection["slug"] == "dev-ops-book":
        return "hands-on-lab"
    return "learning-guide"


def collect_documents(markdown: MarkdownIt) -> list[dict]:
    documents: list[dict] = []
    for collection in COLLECTIONS:
        files = collection.get("files")
        if files is not None:
            paths = [ROOT / file for file in files]
        else:
            paths = []
            for source_root in collection["roots"]:
                paths.extend((ROOT / source_root).rglob("*.md"))
        for source_path in paths:
            if not source_path.is_file() or any(part in IGNORED_NAMES for part in source_path.parts):
                continue
            relative_path = source_path.relative_to(ROOT)
            collection_root = ROOT / collection["roots"][0]
            within_collection = source_path.relative_to(collection_root)
            source = source_path.read_text(encoding="utf-8")
            metadata, source_body = split_frontmatter(source)
            tokens = markdown_tokens(source_body, markdown)
            title = infer_title(source_path, within_collection, collection, metadata, tokens)
            source_tokens = remove_source_title(tokens)
            summary = first_paragraph(source_tokens) or first_paragraph(tokens)
            list_points = top_level_list_points(source_tokens)
            title_text = plain_text(title).casefold()
            if not summary or (
                title_text and (summary.casefold() in title_text or title_text.endswith(summary.casefold()))
            ):
                summary = list_points[0]["title"] if list_points else summary
            if not summary:
                summary = f"Open this source document in the {collection['title']} collection."
            summary = summary[:320]

            document_id = "--".join(slugify(part) for part in within_collection.with_suffix("").parts)
            day = None
            if collection.get("day_series") and within_collection.parent == Path(".") and within_collection.stem.isdigit():
                day = int(within_collection.stem)
            search_text = plain_text(source_body)[:20000]
            documents.append(
                {
                    "id": document_id,
                    "collection": collection,
                    "collection_slug": collection["slug"],
                    "collection_title": collection["title"],
                    "source_path": source_path,
                    "source_relative": relative_path,
                    "relative_path": within_collection,
                    "title": title,
                    "summary": summary,
                    "template": infer_template(collection, within_collection),
                    "day": day,
                    "metadata": metadata,
                    "tokens": source_tokens,
                    "headings": token_headings(source_tokens),
                    "list_points": list_points,
                    "search_text": search_text,
                }
            )
    documents.sort(
        key=lambda doc: (
            doc["collection_slug"],
            (0, doc["day"]) if doc["day"] is not None else (1, natural_key(doc["relative_path"].as_posix())),
        )
    )
    seen: set[tuple[str, str]] = set()
    for document in documents:
        key = (document["collection_slug"], document["id"])
        if key in seen:
            raise ValueError(f"Duplicate generated document id: {key}")
        seen.add(key)
        document["output_path"] = (
            Path("collections")
            / document["collection_slug"]
            / "pages"
            / f"{document['id']}.html"
        )
    return documents


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(self.parts)).strip()


class HtmlRewriter(HTMLParser):
    BLOCKED_TAGS = {"script", "iframe", "object", "embed", "style"}
    VOID_TAGS = {"area", "base", "br", "col", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

    def __init__(
        self,
        root: Path,
        output: Path,
        source_path: Path,
        page_path: Path,
        page_map: dict[Path, Path],
        headings: list[dict[str, str]],
        warnings: list[str],
        list_points: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(convert_charrefs=False)
        self.root = root
        self.output = output
        self.source_path = source_path
        self.page_path = page_path
        self.page_map = page_map
        self.headings = headings
        self.list_points = list_points or []
        self.list_depth = 0
        self.list_point_index = 0
        self.warnings = warnings
        self.heading_index = 0
        self.blocked: list[str] = []
        self.unwrapped_anchors = 0
        self.result: list[str] = []

    def _copy_source(self, target: Path) -> Path | None:
        try:
            relative = target.resolve().relative_to(self.root)
        except ValueError:
            return None
        destination = self.output / "source" / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file() and not destination.exists():
            shutil.copy2(target, destination)
        return destination

    def _rewrite_url(self, value: str, attribute: str) -> str:
        parts = urlsplit(value)
        if parts.scheme or parts.netloc or not parts.path:
            scheme = parts.scheme.casefold()
            allowed = {"https", "http", "mailto", "tel"} if attribute in {"href", "action"} else {"https", "http", "data"}
            if scheme and scheme not in allowed:
                self.warnings.append(f"Unsafe {attribute} URL in {self.source_path}: {value}")
                return "#"
            return value

        decoded_path = unquote(parts.path)
        if decoded_path.startswith("/"):
            target = (self.root / decoded_path.lstrip("/")).resolve()
        else:
            target = (self.source_path.parent / decoded_path).resolve()
        try:
            target.relative_to(self.root)
        except ValueError:
            self.warnings.append(f"Local URL escapes repository in {self.source_path}: {value}")
            return "#"

        if not target.exists():
            self.warnings.append(f"Missing local URL in {self.source_path}: {value}")
            return value

        destination = self.page_map.get(target)
        if destination is None:
            destination = self._copy_source(target)
        if destination is None:
            self.warnings.append(f"Could not package local URL in {self.source_path}: {value}")
            return value

        relative_url = os.path.relpath(destination, self.page_path.parent).replace(os.sep, "/")
        encoded_url = quote(relative_url, safe="/-._~")
        return urlunsplit(("", "", encoded_url, parts.query, parts.fragment))

    def _is_missing_local_reference(self, value: str) -> bool:
        parts = urlsplit(value)
        if parts.scheme or parts.netloc or not parts.path or Path(unquote(parts.path)).suffix:
            return False
        decoded_path = unquote(parts.path)
        target = (
            self.root / decoded_path.lstrip("/")
            if decoded_path.startswith("/")
            else self.source_path.parent / decoded_path
        )
        try:
            resolved = target.resolve()
            resolved.relative_to(self.root)
        except ValueError:
            return False
        if not target.exists():
            return True
        if target.is_dir():
            return not any(
                (target / name).resolve() in self.page_map
                for name in ("README.md", "index.md", "index.html")
            )
        return False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.casefold()
        if tag in self.BLOCKED_TAGS:
            self.blocked.append(tag)
            return
        if self.blocked:
            return
        if tag == "a":
            href = next((value for name, value in attrs if name.casefold() == "href"), None)
            if href and self._is_missing_local_reference(href):
                self.unwrapped_anchors += 1
                self.result.append('<span class="local-resource-path">')
                return

        rewritten: list[tuple[str, str | None]] = []
        for name, value in attrs:
            name = name.casefold()
            if name.startswith("on"):
                continue
            if value is not None and name in {"href", "src", "poster", "action"}:
                value = self._rewrite_url(value, name)
            if name == "style" and value and "url(" in value.casefold():
                continue
            rewritten.append((name, value))

        if re.fullmatch(r"h[1-6]", tag) and self.heading_index < len(self.headings):
            heading_id = self.headings[self.heading_index]["id"]
            self.heading_index += 1
            rewritten = [(name, value) for name, value in rewritten if name != "id"]
            rewritten.append(("id", heading_id))
        if tag in {"ul", "ol"}:
            self.list_depth += 1
        if tag == "li" and self.list_depth == 1 and self.list_point_index < len(self.list_points):
            point_id = self.list_points[self.list_point_index]["id"]
            self.list_point_index += 1
            rewritten = [(name, value) for name, value in rewritten if name != "id"]
            rewritten.append(("id", point_id))
        if tag == "img":
            rewritten.append(("loading", "lazy"))
            rewritten.append(("decoding", "async"))
        self.result.append(self.get_starttag_text_from(tag, rewritten))

    @staticmethod
    def get_starttag_text_from(tag: str, attrs: list[tuple[str, str | None]]) -> str:
        serialized = "".join(
            f' {name}="{html.escape(value, quote=True)}"' if value is not None else f" {name}"
            for name, value in attrs
        )
        return f"<{tag}{serialized}{'/' if tag in HtmlRewriter.VOID_TAGS else ''}>"

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.casefold()
        if self.blocked:
            if tag == self.blocked[-1]:
                self.blocked.pop()
            return
        if tag in {"ul", "ol"}:
            self.list_depth = max(0, self.list_depth - 1)
        if tag == "a" and self.unwrapped_anchors:
            self.unwrapped_anchors -= 1
            self.result.append("</span>")
            return
        if tag not in self.VOID_TAGS:
            self.result.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if not self.blocked:
            self.result.append(data)

    def handle_entityref(self, name: str) -> None:
        if not self.blocked:
            self.result.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if not self.blocked:
            self.result.append(f"&#{name};")

    def handle_comment(self, data: str) -> None:
        if not self.blocked:
            self.result.append(f"<!--{data}-->")

    def rewritten_html(self) -> str:
        return "".join(self.result)


def relative_href(from_path: Path, to_path: Path) -> str:
    return os.path.relpath(to_path, from_path.parent).replace(os.sep, "/")


def reset_output(output: Path) -> None:
    if output.exists():
        marker = output / MARKER
        if not marker.is_file():
            raise RuntimeError(
                f"Refusing to replace {output}: it is not marked as generated by this builder."
            )
        for child in output.iterdir():
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
    output.mkdir(parents=True, exist_ok=True)
    (output / MARKER).write_text("Generated by scripts/build_interactive_docs.py\n", encoding="utf-8")


def render_source(document: dict, markdown: MarkdownIt, page_map: dict[Path, Path], output: Path, warnings: list[str]) -> str:
    body = markdown.renderer.render(document["tokens"], markdown.options, {})
    parser = HtmlRewriter(
        ROOT,
        output,
        document["source_path"],
        output / document["output_path"],
        page_map,
        document["headings"],
        warnings,
        document["list_points"],
    )
    parser.feed(body)
    parser.close()
    return parser.rewritten_html()


def image_count(rendered: str) -> int:
    parser = ImageCounter()
    parser.feed(rendered)
    return parser.count


class ImageCounter(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.count = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.casefold() == "img":
            self.count += 1


def render_learning_points(document: dict) -> str:
    points = [heading for heading in document["headings"] if heading["level"] in {"h2", "h3"}]
    if not points:
        points = [
            {"title": f"Step {index + 1}: {item['title']}", "id": item["id"]}
            for index, item in enumerate(document["list_points"][:24])
        ]
    if not points:
        return '<p class="muted">Read the lesson below and use the source headings to navigate.</p>'
    chips = []
    for heading in points[:24]:
        tag = "Key point" if re.search(r"objective|concept|takeaway|verify|troubleshoot|step|architecture|flow|lab", heading["title"], re.I) else "Section"
        chips.append(
            f'<button class="point-chip" type="button" data-jump="{html.escape(heading["id"], quote=True)}">'
            f'<span>{html.escape(tag)}</span>{html.escape(heading["title"])}</button>'
        )
    return "".join(chips)


def render_doc_page(
    document: dict,
    content_html: str,
    previous: dict | None,
    next_document: dict | None,
    output: Path,
) -> str:
    page_file = output / document["output_path"]
    stylesheet = relative_href(page_file, output / "assets" / "site.css")
    script = relative_href(page_file, output / "assets" / "site.js")
    home = relative_href(page_file, output / "index.html")
    collection_index = relative_href(page_file, output / "collections" / document["collection_slug"] / "index.html")
    source_file = output / "source" / document["source_relative"]
    source_link = relative_href(page_file, source_file)
    previous_link = (
        f'<a class="next-link" href="{relative_href(page_file, output / previous["output_path"])}">← Previous</a>'
        if previous
        else '<span></span>'
    )
    next_link = (
        f'<a class="next-link" href="{relative_href(page_file, output / next_document["output_path"])}">Next →</a>'
        if next_document
        else '<span></span>'
    )
    subtitle = html.escape(document["collection_title"])
    day_label = f'Day {document["day"]:03d} · ' if document["day"] is not None else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{html.escape(document['summary'], quote=True)}">
<title>{html.escape(document['title'])} · {subtitle}</title>
<link rel="stylesheet" href="{html.escape(stylesheet, quote=True)}">
</head>
<body class="document-page">
<header class="topbar">
  <a class="brand" href="{html.escape(home, quote=True)}">DevOps Learning Library</a>
  <nav aria-label="Breadcrumb"><a href="{html.escape(collection_index, quote=True)}">{subtitle}</a></nav>
  <div class="top-actions"><a class="button-link" href="{html.escape(source_link, quote=True)}">Source Markdown</a><button class="button-link" id="print-page" type="button">Print</button></div>
</header>
<main class="document-shell">
  <section class="document-heading">
    <p class="eyebrow">{day_label}{html.escape(document['template'].replace('-', ' ').title())}</p>
    <h1>{html.escape(document['title'])}</h1>
    <p class="lead">{html.escape(document['summary'])}</p>
    <div class="heading-tools">
      <button class="complete-button" id="complete-button" type="button" aria-pressed="false">Mark lesson complete</button>
      <span class="progress-note" id="progress-note"></span>
    </div>
  </section>
  <div class="learning-layout">
    <aside class="learning-sidebar">
      <h2>Explore this lesson</h2>
      <p class="muted">Choose an important point to jump into the source lesson.</p>
      <div class="point-list">{render_learning_points(document)}</div>
      <div class="sidebar-actions"><a href="{html.escape(collection_index, quote=True)}">All {subtitle}</a></div>
    </aside>
    <article class="source-content" id="source-content">{content_html}</article>
  </div>
  <nav class="document-navigation" aria-label="Lesson navigation">{previous_link}{next_link}</nav>
</main>
<dialog class="image-dialog" id="image-dialog"><button class="dialog-close" type="button" aria-label="Close image">×</button><img alt=""></dialog>
<script src="{html.escape(script, quote=True)}" defer></script>
</body>
</html>"""


def card_html(document: dict, output: Path, from_path: Path) -> str:
    destination = output / document["output_path"]
    href = relative_href(from_path, destination)
    day = f'<span class="day-number">Day {document["day"]:03d}</span>' if document["day"] is not None else ""
    search = " ".join([document["title"], document["summary"], document["search_text"]]).casefold()
    return (
        f'<a class="lesson-card" href="{html.escape(href, quote=True)}" '
        f'data-search="{html.escape(search, quote=True)}" '
        f'data-collection="{html.escape(document["collection_slug"], quote=True)}" '
        f'data-template="{html.escape(document["template"], quote=True)}">'
        f'<div class="card-meta">{day}<span>{html.escape(document["template"].replace("-", " "))}</span></div>'
        f'<h3>{html.escape(document["title"])}</h3>'
        f'<p>{html.escape(document["summary"])}</p>'
        '<span class="card-open">Open lesson <span aria-hidden="true">→</span></span></a>'
    )


def collection_gaps(documents: list[dict]) -> list[int]:
    days = sorted({doc["day"] for doc in documents if doc["day"] is not None})
    if not days:
        return []
    return [day for day in range(days[0], days[-1] + 1) if day not in set(days)]


def index_shell(
    title: str,
    description: str,
    cards: str,
    output: Path,
    index_path: Path,
    collection: dict | None = None,
    gap_note: str = "",
) -> str:
    stylesheet = relative_href(index_path, output / "assets" / "site.css")
    script = relative_href(index_path, output / "assets" / "site.js")
    home_href = relative_href(index_path, output / "index.html")
    back_link = (
        f'<a class="button-link" href="{html.escape(home_href, quote=True)}">All collections</a>'
        if collection
        else ""
    )
    filter_options = ""
    if not collection:
        filter_options = '<option value="all">All collections</option>' + "".join(
            f'<option value="{html.escape(item["slug"], quote=True)}">{html.escape(item["title"])}</option>'
            for item in COLLECTIONS
        )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{html.escape(description, quote=True)}">
<title>{html.escape(title)} · DevOps Learning Library</title>
<link rel="stylesheet" href="{html.escape(stylesheet, quote=True)}">
</head>
<body>
<header class="topbar">
  <a class="brand" href="{html.escape(home_href, quote=True)}">DevOps Learning Library</a>
  <span class="top-tagline">Learn by doing · preserve the source · follow the flow</span>
  {back_link}
</header>
<main class="index-shell">
  <section class="hero">
    <p class="eyebrow">INTERACTIVE LEARNING LIBRARY</p>
    <h1>{html.escape(title)}</h1>
    <p class="lead">{html.escape(description)}</p>
    <div class="search-controls">
      <label class="search-label"><span class="sr-only">Search lessons</span><input id="lesson-search" type="search" placeholder="Search lessons, commands, or concepts"></label>
      <label class="select-label"><span class="sr-only">Filter collections</span><select id="collection-filter">{filter_options or '<option value="all">This collection</option>'}</select></label>
      <span class="result-count" id="result-count"></span>
    </div>
    {gap_note}
  </section>
  <section class="lesson-grid" id="lesson-grid">{cards}</section>
  <p class="empty-state" id="empty-state" hidden>No lessons match that search. Try another topic.</p>
</main>
<script src="{html.escape(script, quote=True)}" defer></script>
</body>
</html>"""


def copy_source_markdown(documents: list[dict], output: Path) -> None:
    for document in documents:
        destination = output / "source" / document["source_relative"]
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(document["source_path"], destination)


def build(output: Path = OUTPUT) -> dict:
    output = output.resolve()
    if output != OUTPUT.resolve():
        raise RuntimeError(f"Output must be the repository's interactive-docs directory: {OUTPUT}")
    markdown = MarkdownIt("default", {"html": True, "linkify": False, "typographer": False})
    documents = collect_documents(markdown)
    if not documents:
        raise RuntimeError("No learning Markdown files were found.")

    reset_output(output)
    (output / "assets").mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "scripts" / "assets" / "site.css", output / "assets" / "site.css")
    shutil.copy2(ROOT / "scripts" / "assets" / "site.js", output / "assets" / "site.js")

    page_map = {doc["source_path"].resolve(): output / doc["output_path"] for doc in documents}
    roadmap_root = ROOT / "devops-2027-roadmap"
    roadmap_index = output / "collections" / "devops-2027-roadmap" / "index.html"
    page_map[(roadmap_root / "index.html").resolve()] = roadmap_index
    page_map[(roadmap_root / "interactive-overview.html").resolve()] = roadmap_index
    for topic_page in roadmap_root.rglob("interactive.html"):
        notes = topic_page.parent / "NOTES.md"
        if notes.resolve() in page_map:
            page_map[topic_page.resolve()] = page_map[notes.resolve()]
    copy_source_markdown(documents, output)
    warnings: list[str] = []

    by_collection: dict[str, list[dict]] = {}
    for document in documents:
        by_collection.setdefault(document["collection_slug"], []).append(document)

    for collection in COLLECTIONS:
        collection_docs = by_collection.get(collection["slug"], [])
        for index, document in enumerate(collection_docs):
            if collection.get("day_series") and document["day"] is not None:
                sequence = [item for item in collection_docs if item["day"] is not None]
            else:
                sequence = collection_docs
            sequence_index = sequence.index(document) if document in sequence else -1
            previous = sequence[sequence_index - 1] if sequence_index > 0 else None
            next_document = sequence[sequence_index + 1] if 0 <= sequence_index < len(sequence) - 1 else None

            rendered = render_source(document, markdown, page_map, output, warnings)
            page = output / document["output_path"]
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text(render_doc_page(document, rendered, previous, next_document, output), encoding="utf-8")
            document["image_count"] = image_count(rendered)
            document["sections"] = document["headings"]
            document["page"] = document["output_path"].as_posix()
            document["source"] = document["source_relative"].as_posix()
            document["source_url"] = relative_href(page, output / "source" / document["source_relative"])
            del document["source_path"]
            del document["source_relative"]
            del document["relative_path"]
            del document["tokens"]
            del document["list_points"]
            del document["metadata"]
            del document["collection"]

        collection_index_path = Path("collections") / collection["slug"] / "index.html"
        collection_index = output / collection_index_path
        collection_index.parent.mkdir(parents=True, exist_ok=True)
        cards = "".join(card_html(doc, output, collection_index) for doc in collection_docs)
        gaps = collection_gaps(collection_docs) if collection.get("day_series") else []
        gap_note = ""
        if gaps:
            shown = ", ".join(f"{day:03d}" for day in gaps[:16])
            suffix = " …" if len(gaps) > 16 else ""
            gap_note = f'<p class="gap-note">Unpublished day numbers: {html.escape(shown + suffix)}. No placeholder lessons were generated.</p>'
        collection_index.write_text(
            index_shell(
                collection["title"],
                collection["description"],
                cards,
                output,
                collection_index,
                collection,
                gap_note,
            ),
            encoding="utf-8",
        )

    serialized_docs = [
        {
            key: value
            for key, value in doc.items()
            if key
            in {
                "id",
                "collection_slug",
                "collection_title",
                "title",
                "summary",
                "template",
                "day",
                "search_text",
                "image_count",
                "sections",
                "page",
                "source",
                "source_url",
            }
        }
        for doc in documents
    ]
    (output / "manifest.json").write_text(
        json.dumps(
            {
                "title": "DevOps Learning Library",
                "collections": [
                    {
                        "slug": collection["slug"],
                        "title": collection["title"],
                        "description": collection["description"],
                        "document_count": len(by_collection.get(collection["slug"], [])),
                    }
                    for collection in COLLECTIONS
                ],
                "documents": serialized_docs,
                "warnings": sorted(set(warnings)),
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    home_cards = "".join(
        f'<a class="collection-card" href="collections/{html.escape(collection["slug"], quote=True)}/index.html">'
        f'<span class="collection-count">{len(by_collection.get(collection["slug"], []))} lessons</span>'
        f'<h2>{html.escape(collection["title"])}</h2><p>{html.escape(collection["description"])}</p>'
        '<span class="card-open">Explore collection →</span></a>'
        for collection in COLLECTIONS
    )
    all_cards = "".join(card_html(doc, output, output / "index.html") for doc in documents)
    (output / "index.html").write_text(
        index_shell(
            "Explore the DevOps Learning Library",
            f"{len(documents)} source-based lessons across {len(COLLECTIONS)} collections. Search topics, follow hands-on steps, and verify what you learned.",
            home_cards + '<h2 class="all-lessons-heading">All lessons</h2>' + all_cards,
            output,
            output / "index.html",
        ),
        encoding="utf-8",
    )

    return {
        "document_count": len(documents),
        "collection_count": len(COLLECTIONS),
        "image_count": sum(doc.get("image_count", 0) for doc in documents),
        "warnings": sorted(set(warnings)),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true", help="discover documents without writing the site")
    args = parser.parse_args()
    if args.check_only:
        markdown = MarkdownIt("default")
        documents = collect_documents(markdown)
        print(f"Discovered {len(documents)} Markdown lessons across {len(COLLECTIONS)} collections.")
        return 0
    result = build()
    print(
        f"Built {result['document_count']} lessons in {result['collection_count']} collections "
        f"with {result['image_count']} images at {OUTPUT}."
    )
    if result["warnings"]:
        print(f"Local-link warnings: {len(result['warnings'])}")
        for warning in result["warnings"][:40]:
            print(f"  - {warning}")
        if len(result["warnings"]) > 40:
            print(f"  … and {len(result['warnings']) - 40} more")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
