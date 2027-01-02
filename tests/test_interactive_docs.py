import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from build_interactive_docs import (
    HtmlRewriter,
    MarkdownIt,
    collect_documents,
    natural_key,
    slugify,
    top_level_list_points,
)


class InteractiveDocsTests(unittest.TestCase):
    def test_natural_sort_handles_numeric_and_text_paths(self):
        paths = ["assets/phase-02.md", "00-front-matter.md", "01-intro.md"]
        self.assertEqual(
            sorted(paths, key=natural_key),
            ["00-front-matter.md", "01-intro.md", "assets/phase-02.md"],
        )

    def test_slugify_is_stable_for_titles_and_paths(self):
        self.assertEqual(slugify("VPC, Subnets & NAT"), "vpc-subnets-nat")

    def test_rewrites_markdown_links_and_copies_images(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "repo"
            output = root / "interactive-docs"
            source = root / "100-days-aws" / "001.md"
            image = root / "100-days-aws" / "images" / "step.png"
            target_source = root / "100-days-aws" / "002.md"
            current_page = output / "collections" / "100-days-aws" / "pages" / "001.html"
            target_page = output / "collections" / "100-days-aws" / "pages" / "002.html"
            source.parent.mkdir(parents=True)
            image.parent.mkdir(parents=True)
            image.write_bytes(b"image")
            target_source.write_text("# Day 2\n", encoding="utf-8")
            page_map = {target_source.resolve(): target_page}
            warnings = []
            parser = HtmlRewriter(
                root,
                output,
                source,
                current_page,
                page_map,
                [{"title": "Verify", "id": "verify", "level": "h2"}],
                warnings,
            )
            parser.feed(
                '<h2>Verify</h2><img src="images/step.png">'
                '<a href="002.md#verify">next</a>'
            )
            parser.close()
            rendered = parser.rewritten_html()

            self.assertIn('id="verify"', rendered)
            self.assertIn('src="../../../source/100-days-aws/images/step.png"', rendered)
            self.assertIn('href="002.html#verify"', rendered)
            self.assertTrue((output / "source" / "100-days-aws" / "images" / "step.png").is_file())
            self.assertEqual(warnings, [])

    def test_removes_active_content_and_warns_on_javascript_urls(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "interactive-docs"
            source = root / "lesson.md"
            warnings = []
            parser = HtmlRewriter(root, output, source, output / "lesson.html", {}, [], warnings)
            parser.feed('<script>alert(1)</script><a href="javascript:alert(1)">bad</a>')
            parser.close()

            self.assertNotIn("<script>", parser.rewritten_html())
            self.assertIn('href="#"', parser.rewritten_html())
            self.assertEqual(len(warnings), 1)

    def test_missing_extensionless_lab_path_is_rendered_as_code(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "phase" / "README.md"
            source.parent.mkdir()
            parser = HtmlRewriter(root, root / "site", source, root / "site" / "page.html", {}, [], [])
            parser.feed('<a href="terraform/tls">terraform/tls</a>')
            parser.close()

            self.assertEqual(parser.rewritten_html(), '<span class="local-resource-path">terraform/tls</span>')

    def test_existing_empty_directory_reference_is_not_a_dead_link(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "phase" / "README.md"
            (source.parent / "generated-directory").mkdir(parents=True)
            parser = HtmlRewriter(root, root / "site", source, root / "site" / "page.html", {}, [], [])
            parser.feed('<a href="generated-directory/">generated-directory/</a>')
            parser.close()

            self.assertEqual(
                parser.rewritten_html(),
                '<span class="local-resource-path">generated-directory/</span>',
            )

    def test_generic_mlop_day_title_uses_the_task_description(self):
        documents = collect_documents(MarkdownIt("default"))
        day = next(
            document
            for document in documents
            if document["collection_slug"] == "100-days-ml-ops" and document["day"] == 5
        )
        self.assertIn("Makefile", day["title"])
        self.assertNotIn("Observe the failure", day["title"])

    def test_top_level_list_points_skip_nested_items(self):
        tokens = MarkdownIt("default").parse(
            "- Sign in to the console.\n"
            "- Open the service menu.\n"
            "  - Choose the correct region.\n"
        )
        self.assertEqual(
            [point["title"] for point in top_level_list_points(tokens)],
            ["Sign in to the console.", "Open the service menu."],
        )

    def test_headingless_aws_lesson_uses_steps_for_summary_and_navigation(self):
        documents = collect_documents(MarkdownIt("default"))
        day = next(
            document
            for document in documents
            if document["collection_slug"] == "100-days-aws" and document["day"] == 1
        )
        self.assertEqual(day["summary"], "Log in using the provided console URL.")
        self.assertEqual(len(day["list_points"]), 8)


if __name__ == "__main__":
    unittest.main()
